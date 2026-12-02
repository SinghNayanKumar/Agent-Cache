"""CPU simulation of KV-cache reuse with N concurrent agents sharing one GPU KV pool.

Not an engine measurement: it replays the synthetic branching traces against a model of SGLang's
radix cache (compressed radix tree over token ids, page size 1, whole-leaf LRU eviction, input +
generated tokens inserted after each request) and reports R/P = recomputed / prompt tokens only.
No timing. Policies:
  B0   LRU.
  A0   LRU + on abandon, free the nodes only the closed branch reaches (deepest first, unlocked leaves).
  PRIO LRU that evicts nodes reached by no open branch first (priority-only ablation).
Concurrency N: N agents each replay one task at a time, their events interleaved round-robin; when an
agent finishes a task it starts the next. All agents share one capacity C (tokens). Requests are
atomic (no batch-level locks), so concurrency only adds cross-agent memory contention.
Usage: python3 sandbox/concurrency/sim/concurrency_sim.py TRACE.json [TRACE.json ...] > sandbox/concurrency/sim/out.txt
"""
import hashlib
import itertools
import json
import sys


class Node:
    __slots__ = ('key', 'children', 'parent', 'last', 'alive', 'locked')

    def __init__(self, key, parent):
        self.key, self.children, self.parent = key, {}, parent
        self.last, self.alive, self.locked = 0, True, False


class Cache:
    def __init__(self, cap):
        self.root = Node((), None)
        self.cap, self.size, self.clock = cap, 0, itertools.count(1)
        self.evicted = 0

    def match(self, seq):
        """(matched tokens, path of nodes); splits a partially matched edge."""
        node, i, path, t = self.root, 0, [], next(self.clock)
        while i < len(seq):
            ch = node.children.get(seq[i])
            if ch is None:
                break
            k = ch.key
            n = 0
            while n < len(k) and i + n < len(seq) and k[n] == seq[i + n]:
                n += 1
            if n < len(k):            # split ch at n
                mid = Node(k[:n], node)
                node.children[seq[i]] = mid
                ch.key, ch.parent = k[n:], mid
                mid.children[ch.key[0]] = ch
                mid.last = ch.last
                ch = mid
            ch.last = t
            path.append(ch)
            node, i = ch, i + n
            if n < len(ch.key):
                break
        return i, path, node

    def leaves(self):
        out, st = [], [self.root]
        while st:
            n = st.pop()
            if n.children:
                st.extend(n.children.values())
            elif n is not self.root:
                out.append(n)
        return out

    def free(self, n):
        del n.parent.children[n.key[0]]
        n.alive = False
        self.size -= len(n.key)

    def evict(self, need, rank):
        while self.size + need > self.cap:
            cands = [l for l in self.leaves() if not l.locked]
            if not cands:
                raise RuntimeError('infeasible: capacity below one request')
            v = min(cands, key=rank)
            self.evicted += len(v.key)
            self.free(v)

    def insert(self, seq, rank):
        """Insert seq; returns (hit tokens, terminal node). Evicts first so the result fits."""
        hit, path, node = self.match(seq)
        for p in path:
            p.locked = True
        self.evict(len(seq) - hit, rank)
        for p in path:
            p.locked = False
        if hit < len(seq):
            leaf = Node(tuple(seq[hit:]), node)
            leaf.last = next(self.clock)
            node.children[leaf.key[0]] = leaf
            self.size += len(leaf.key)
            node = leaf
        return hit, node


def ancestors(n):
    while n is not None and n.parent is not None:
        yield n
        n = n.parent


def output_ids(prompt, n):
    """Greedy decoding regenerates the same continuation for the same prompt: deterministic ids."""
    h = int(hashlib.sha1(repr(prompt).encode()).hexdigest()[:12], 16)
    return [-(h * 1000 + k) for k in range(n)]


def simulate(tasks, cap, conc, policy):
    cache = Cache(cap)
    owned = {}                      # (agent task, branch) -> list of terminal nodes, open branches only
    queue = list(tasks)
    agents = [None] * conc          # (task_index, iterator)
    P = R = 0

    def open_nodes(exclude=None):
        s = set()
        for k, leaves in owned.items():
            if k == exclude:
                continue
            for l in leaves:
                if l.alive:
                    s.update(ancestors(l))
        return s

    def rank(n):
        if policy == 'PRIO' and n not in prot_cache[0]:
            return (0, n.last)
        return (1, n.last)
    prot_cache = [set()]

    qi = 0
    def next_task(a):
        nonlocal qi
        if qi < len(queue):
            t = queue[qi]; qi += 1
            agents[a] = (qi, iter(t['events']))
        else:
            agents[a] = None
    for a in range(conc):
        next_task(a)
    while any(agents):
        for a in range(conc):
            while agents[a] is not None:
                tid, it = agents[a]
                ev = next(it, None)
                if ev is None:
                    next_task(a); continue
                key = (tid, ev['branch'])
                op = ev['op']
                if op in ('open', 'fork'):
                    owned.setdefault(key, [])
                elif op == 'request':
                    if policy == 'PRIO':
                        prot_cache[0] = open_nodes()
                    seq = ev['input_ids']
                    hit, _ = cache.insert(seq, rank)
                    P += len(seq); R += len(seq) - min(hit, len(seq))
                    _, leaf = cache.insert(seq + output_ids(seq, ev['max_new_tokens']), rank)
                    # Record the whole path, as the plugin records a request's tree path on release.
                    owned.setdefault(key, []).extend(ancestors(leaf))
                    break           # one request per agent per round
                elif op == 'abandon':
                    leaves = owned.pop(key, [])
                    if policy == 'A0':
                        prot = open_nodes()
                        cands = {n for l in leaves if l.alive for n in ancestors(l)} - prot
                        for n in sorted(cands, key=lambda n: -sum(1 for _ in ancestors(n))):
                            if n.alive and not n.children and not n.locked:
                                cache.free(n)
    return R / P, cache.evicted


def main():
    traces = []
    for f in sys.argv[1:]:
        traces += json.load(open(f))['traces']
    ws = 45783   # largest per-task working set on Delta (E1); toy traces measure 45,841
    print(f'{len(traces)} tasks; capacities in tokens; R/P per policy')
    # Calibration: one agent, per-task isolation as on Delta (fresh cache per task).
    print('calibration (N=1, cache reset per task, first 10 tasks = seed 100):')
    for frac in (0.25, 0.5, 1.0):
        cap = round(frac * ws)
        row = []
        for pol in ('B0', 'PRIO', 'A0'):
            r = [simulate([t], cap, 1, pol)[0] * sum(len(e['input_ids']) for e in t['events'] if e['op'] == 'request')
                 for t in traces[:10]]
            p = sum(sum(len(e['input_ids']) for e in t['events'] if e['op'] == 'request') for t in traces[:10])
            row.append(f'{pol} {sum(r)/p:.3f}')
        print(f'  {frac:.2f} ws ({cap}): ' + '  '.join(row))
    for cap, label in ((316167, 'B_max (A100, measured)'), (round(0.25 * 316167), '25% B_max')):
        print(f'shared cache {cap} tokens = {label}:')
        for conc in (1, 2, 4, 8, 12, 16, 24, 32):
            row = []
            for pol in ('B0', 'PRIO', 'A0'):
                rp, ev = simulate(traces, cap, conc, pol)
                row.append(f'{pol} {rp:.3f} (evicted {ev/1e3:.0f}k)')
            print(f'  N={conc:2d}: ' + '  '.join(row), flush=True)


if __name__ == '__main__':
    main()
