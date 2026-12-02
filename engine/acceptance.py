"""GPU acceptance suite for the AgentCache SGLang plugin (docs/ENGINE_INTEGRATION.md §5, §7).

Runs inside the pinned container on one GPU, from the repo root:
  PYTHONPATH=engine python3 engine/acceptance.py --model SNAPSHOT --out provenance/agentcache_acceptance.json
Starts four servers: A0 (device only, small cap so ordinary LRU also runs),
A1 (HiCache host tier), A1 with --agentcache-sync-transfers and the
priority-only ablation (A0 with --agentcache-priority-only). Every case
checks event acknowledgements, prefix-hit semantics (cached_tokens) and, at the
end of each server, that the KV pool reconciles (available tokens return to the
post-reset baseline, nothing deferred, tree sanity_check passes). Only when all
hard checks pass is provenance/agentcache_patch.txt written with the plugin's
content hash, which the harness then pins as agentcache_patch_commit.
"""
import argparse
import json
import os
import random
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'engine'))
from agentcache.http import Client  # noqa: E402
from agentcache_sglang import patch_id  # noqa: E402

RNG = random.Random(7)


CAP = 6000   # KV token cap of the acceptance servers (--cap)


def toks(n):
    return [RNG.randrange(1000, 30000) for _ in range(n)]


class Fail(AssertionError):
    pass


class Server:
    def __init__(self, args, name, extra):
        self.name, self.port = name, args.port
        self.base = f'http://127.0.0.1:{self.port}'
        self.c = Client(self.base, 600)
        argv = [sys.executable, '-m', 'sglang.launch_server', '--model-path', args.model,
                '--host', '127.0.0.1', '--port', str(self.port), '--dtype', 'bfloat16',
                '--context-length', '8192', '--max-running-requests', '1', '--stream-interval', '1',
                '--mem-fraction-static', '0.8', '--radix-eviction-policy', 'lru',
                '--radix-cache-backend', 'agentcache', '--enable-metrics'] + extra
        env = dict(os.environ, SGLANG_UNIFIED_RADIX_TREE_CORE_BACKEND='python', PYTHONPATH=str(ROOT / 'engine') + os.pathsep + os.environ.get('PYTHONPATH', ''))
        self.log = open(Path(args.logdir) / f'acceptance_{name}.log', 'w')
        self.proc = subprocess.Popen(argv, stdout=self.log, stderr=subprocess.STDOUT, env=env,
                                     start_new_session=True)
        t0 = time.time()
        while True:
            if self.proc.poll() is not None:
                raise RuntimeError(f'{name}: server exited, see {self.log.name}')
            try:
                Client(self.base, 2).request('/health'); break
            except Exception:
                if time.time() - t0 > 900:
                    raise TimeoutError(f'{name}: startup timeout')
                time.sleep(2)

    def stop(self):
        import signal
        if self.proc.poll() is None:
            os.killpg(self.proc.pid, signal.SIGTERM)
            try:
                self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid, signal.SIGKILL); self.proc.wait()
        self.log.close()


class Session:
    """One logical agent task: numbered lifecycle events plus tagged requests."""
    count = 0

    def __init__(self, srv):
        Session.count += 1
        self.srv, self.sid, self.eid, self.prompt = srv, f'acc{Session.count}', 0, {}

    def event(self, op, branch, expect_ok=True, **kw):
        ev = {'id': self.eid, 'op': op, 'branch': branch, 'session_id': self.sid,
              'depends_on': [self.eid - 1] if self.eid else [], **kw}
        self.eid += 1
        return post_event(self.srv, ev, expect_ok)

    def open(self, b, ids):
        self.prompt[b] = list(ids); return self.event('open', b, input_ids=list(ids))

    def fork(self, b, parent, ids):
        self.prompt[b] = list(ids); return self.event('fork', b, parent=parent, input_ids=list(ids))

    def gen(self, b, ids, n=8):
        self.prompt[b] = list(ids)
        return self.srv.c.generate(list(ids), n, {'agentcache': {'session_id': self.sid, 'branch_id': b}})


def post_event(srv, ev, expect_ok=True):
    try:
        r = srv.c.request('/agentcache/event', ev, 'POST')
    except urllib.error.HTTPError as e:
        body = json.loads(e.read().decode() or '{}')
        if expect_ok:
            raise Fail(f'event {ev["op"]} {ev["branch"]} rejected: {body}')
        return {'http_status': e.code, **body}
    if expect_ok and (r.get('success') is not True or r.get('ack_event_id') != ev['id']):
        raise Fail(f'event not acknowledged: {r}')
    if not expect_ok:
        raise Fail(f'event should have been rejected: {ev} -> {r}')
    return r


def stats(srv, check=False):
    return srv.c.request('/agentcache/stats' + ('?check=1' if check else ''))


def reset(srv):
    srv.c.request('/agentcache/reset', {}, 'POST')
    srv.c.request('/flush_cache?timeout=30', {}, 'POST')


def need(cond, msg):
    if not cond:
        raise Fail(msg)


# ---------------------------------------------------------------- A0 cases (§5)
def case_shared_root(srv, notes):
    s = Session(srv); P = toks(600)
    s.open('R', P); s.gen('R', P)
    s.fork('A', 'R', P); s.fork('B', 'R', P)
    xa, xb = P + toks(200), P + toks(200)
    s.gen('A', xa); ref = s.gen('B', xb)
    r = s.event('abandon', 'A')
    need(r['reclaimed_tokens'] >= 200, f'A exclusive tokens not reclaimed: {r}')
    need(r['reclaimed_tokens'] < 600, f'shared prefix freed with A: {r}')
    again = s.gen('B', xb + toks(20))
    need(again['cached_tokens'] >= len(xb), f'B lost its prefix after A closed: {again["cached_tokens"]}')
    notes['b_output_stable'] = again['output_ids'] is not None and ref['output_ids'] is not None
    for b in ('B', 'R'):
        s.event('abandon', b)


def case_parent_closes(srv, notes):
    s = Session(srv); P = toks(500); q = P + toks(100)
    s.open('R', P); s.gen('R', q, n=32)
    s.fork('C', 'R', q)
    r = s.event('abandon', 'R')
    need(r['reclaimed_tokens'] <= 40, f'parent close freed the child ancestors: {r}')
    out = s.gen('C', q + toks(30))
    need(out['cached_tokens'] >= len(q), f'child lost ancestors: {out["cached_tokens"]} < {len(q)}')
    s.event('abandon', 'C')


def case_duplicates(srv, notes):
    s = Session(srv); P = toks(300)
    s.open('R', P); s.gen('R', P)
    first = s.event('abandon', 'R')
    gap = s.eid; s.eid += 1              # an id never sent: arriving late it is stale
    dup = post_event(srv, {'id': s.eid - 2, 'op': 'abandon', 'branch': 'R', 'session_id': s.sid,
                           'depends_on': [s.eid - 3]})
    need(dup.get('duplicate') and dup['reclaimed_tokens'] == first['reclaimed_tokens'], f'duplicate not idempotent: {dup}')
    repeat = s.event('abandon', 'R')
    need(repeat.get('reclaimed_tokens', 0) == 0, f'repeat close freed again: {repeat}')
    conflict = post_event(srv, {'id': s.eid - 1, 'op': 'suspend', 'branch': 'R', 'session_id': s.sid}, False)
    stale = post_event(srv, {'id': gap, 'op': 'abandon', 'branch': 'R', 'session_id': s.sid}, False)
    unknown = s.event('abandon', 'never-opened', expect_ok=False)
    ghost = post_event(srv, {'id': 0, 'op': 'abandon', 'branch': 'R', 'session_id': 'no-such-session'}, False)
    for name, r in (('conflict', conflict), ('stale', stale), ('unknown', unknown), ('ghost', ghost)):
        need(r.get('http_status') == 400, f'{name} not rejected: {r}')
    bad = None
    try:
        srv.c.generate(P + [1], 4, {'agentcache': {'session_id': s.sid, 'branch_id': 'R'}})
    except Exception as e:
        bad = str(e)
    need(bad is not None, 'request on a closed handle was accepted')


def case_abandon_running(srv, notes):
    s = Session(srv); P = toks(800)
    s.open('D', P)
    res = {}
    t = threading.Thread(target=lambda: res.update(out=s.gen('D', P, n=400)))
    t.start(); time.sleep(1.0)
    r = s.event('abandon', 'D')
    t.join()
    need('out' in res and res['out']['completion_tokens'] == 400, 'running request did not complete')
    notes['abandon_running_response'] = {k: r.get(k) for k in ('reclaimed_tokens', 'deferred_locked_tokens')}
    time.sleep(0.5)
    st = stats(srv)
    need(st['deferred_nodes'] == 0, f'deferred nodes left after the request finished: {st}')
    need(st['counters'].get('record_orphan', 0) >= 1 or r.get('deferred_locked_tokens', 0) > 0,
         f'running request was not tracked: {st["counters"]}')
    need(st['counters'].get('retry_reclaimed_tokens', 0) >= 800, f'orphan KV not reclaimed after release: {st["counters"]}')


def case_lru_then_abandon(srv, notes, cap):
    s = Session(srv); P = toks(700)
    s.open('E', P); s.gen('E', P + toks(100))
    for i in range(2):   # each request alone needs ~90% of the cap: native LRU must evict E
        x = toks(int(cap * 0.9))
        s.open(f'F{i}', x); s.gen(f'F{i}', x, n=4); s.event('abandon', f'F{i}')
    r = s.event('abandon', 'E')
    notes['lru_abandon'] = {k: r.get(k) for k in ('stale_refs', 'reclaimed_tokens', 'skipped_shared')}
    need(r.get('stale_refs', 0) >= 1 or r.get('reclaimed_tokens', 0) < 800, f'no evidence LRU ran first: {r}')
    st = stats(srv, check=True)
    need(st.get('sanity_check') == 'ok', f'tree invariants broken: {st.get("sanity_check")}')


def case_split_after_fork(srv, notes):
    s = Session(srv); P = toks(400); a = toks(200)
    s.open('R', P); s.gen('R', P + a)
    k = P + a[:100]
    s.fork('S', 'R', k)                          # fork inside an existing radix edge
    s.gen('S', k + toks(50))                     # its insert splits R's node
    r = s.event('abandon', 'R')
    need(100 <= r['reclaimed_tokens'] <= 130, f'split ownership wrong (expected R tail ~100+8): {r}')
    out = s.gen('S', s.prompt['S'] + toks(10))
    need(out['cached_tokens'] >= len(k) + 50, f'S lost the split prefix: {out["cached_tokens"]}')
    s.event('abandon', 'S')


def case_generated_differs(srv, notes):
    s = Session(srv); P = toks(300)
    s.open('R', P); first = s.gen('R', P, n=16)
    w = [t for t in toks(16)]
    if first['output_ids'] and w[:1] == first['output_ids'][:1]:
        w[0] = (w[0] + 1) % 30000
    out = s.gen('R', P + w)
    need(out['cached_tokens'] <= len(P) + 1, f'reused generated tokens for a different prompt: {out["cached_tokens"]}')
    s.event('abandon', 'R')


def case_same_suffix(srv, notes):
    s = Session(srv); suffix = toks(300)
    s.open('X', toks(200) + suffix); s.gen('X', s.prompt['X'])
    s.open('Y', toks(200) + suffix); out = s.gen('Y', s.prompt['Y'])
    need(out['cached_tokens'] < 50, f'suffix-only sharing: {out["cached_tokens"]}')
    s.event('abandon', 'X'); s.event('abandon', 'Y')


def case_close_reopen(srv, notes):
    s = Session(srv); x = toks(400)
    s.open('G', x); a = s.gen('G', x, n=16)
    s.event('abandon', 'G')
    s.open('G2', x); b = s.gen('G2', x, n=16)
    notes['reopen_cached_tokens'] = b['cached_tokens']
    notes['reopen_outputs_equal'] = a['output_ids'] == b['output_ids']
    s.event('abandon', 'G2')


def case_many_cycles(srv, notes, cycles=40):
    s = Session(srv); P = toks(300)
    s.open('R', P); s.gen('R', P)
    before = stats(srv)
    for i in range(cycles):
        x = P + toks(64)
        s.fork(f'c{i}', 'R', P); s.gen(f'c{i}', x, n=8)
        r = s.event('abandon', f'c{i}')
        need(r['reclaimed_tokens'] >= 64, f'cycle {i}: nothing reclaimed {r}')
    after = stats(srv)
    need(abs(after['available_tokens'] - before['available_tokens']) <= 16,
         f'leak over {cycles} cycles: {before["available_tokens"]} -> {after["available_tokens"]}')
    s.event('abandon', 'R')


def case_missing_close(srv, notes):
    s = Session(srv); x = toks(300)
    s.open('H', x); s.gen('H', x)       # never closed: cleanup is the task-end reset
    s.open('H2', toks(300)); s.gen('H2', s.prompt['H2'])
    s.event('abandon', 'H2')


# ---------------------------------------------------------------- A1 cases (§7)
def settle(srv, sec=1.5):
    time.sleep(sec)   # let write-through copies finish before suspending


def push_out(srv, extra):
    """Create memory pressure: a throwaway branch needs `extra` tokens more than the free pool,
    so SGLang's eviction must free them; AgentCache's preference decides which nodes go first."""
    n = stats(srv)['available_tokens'] + extra
    # SGLang rejects prompts longer than min(context, KV capacity) - 6 tokens.
    need(n <= CAP - 16, f'push_out needs a {n}-token prompt: too close to the KV cap')
    f = Session(srv); x = toks(n)
    f.open('F', x); f.gen('F', x, n=1); f.event('abandon', 'F')
    return n


def suspend_and_evict(srv, s, branch, tokens):
    """Suspend `branch` (A1: its exclusive nodes go to the front of eviction), then create
    pressure so the native eviction moves them to the host tier."""
    settle(srv)                                  # write-through copies done: eviction demotes, not drops
    r = s.event('suspend', branch)
    need(r.get('deprioritized_tokens', 0) >= tokens, f'suspend did not mark {branch} for eviction: {r}')
    # The suspended branch's tokens are one leaf at the front of eviction: a small overshoot evicts
    # the whole node, and keeps the pressure prompt well below the request-length limit.
    push_out(srv, 16)
    return r


def case_suspend_resume(srv, notes):
    s = Session(srv); P = toks(500); a = P + toks(300)
    s.open('R', P); s.gen('R', a, n=16)
    first = s.gen('R', a, n=16)          # reference on the same cached path as the post-resume request
    s.fork('B', 'R', P); xb = P + toks(100); s.gen('B', xb)
    suspend_and_evict(srv, s, 'R', 300)
    ob = s.gen('B', xb + toks(5))
    notes['live_after_pressure'] = {k: ob.get(k) for k in ('cached_tokens', 'cached_device_tokens')}
    dev = ob.get('cached_device_tokens')
    need((dev if dev is not None else ob['cached_tokens']) >= len(xb),
         f'live branch B was evicted before suspended R: {notes["live_after_pressure"]}')
    s.event('resume', 'R')
    again = s.gen('R', a, n=16)
    notes['resume_cached'] = {k: again.get(k) for k in ('cached_tokens', 'cached_device_tokens', 'cached_host_tokens')}
    # SGLang always recomputes the last prompt token, so 299 of R's 300 own tokens can be host hits.
    need((again.get('cached_host_tokens') or 0) >= 250, f'resume did not reuse host KV: {notes["resume_cached"]}')
    need(again['output_ids'] == first['output_ids'], 'outputs differ after host round trip')
    s.event('abandon', 'R'); s.event('abandon', 'B')


def case_suspend_no_pressure(srv, notes):
    """Without pressure a suspended branch stays on the GPU (moved only when memory is needed)."""
    s = Session(srv); P = toks(600)
    s.open('R', P); s.gen('R', P)
    settle(srv); s.event('suspend', 'R'); s.event('resume', 'R')
    again = s.gen('R', P + toks(5))
    notes['cached'] = {k: again.get(k) for k in ('cached_tokens', 'cached_device_tokens', 'cached_host_tokens')}
    need(again['cached_tokens'] >= len(P) and not again.get('cached_host_tokens'),
         f'suspend moved KV without memory pressure: {notes["cached"]}')
    s.event('abandon', 'R')


def case_abandon_host_only(srv, notes):
    s = Session(srv); P = toks(500)
    s.open('R', P); s.gen('R', P)
    s.fork('A', 'R', P); s.gen('A', P + toks(300))
    s.fork('B', 'R', P); s.gen('B', P + toks(100))
    suspend_and_evict(srv, s, 'A', 300)
    host_before = stats(srv).get('host_available_tokens')
    r = s.event('abandon', 'A')
    need(r.get('reclaimed_host_tokens', 0) >= 300, f'host copy of A not freed: {r}')
    host_after = stats(srv).get('host_available_tokens')
    notes['host_available'] = [host_before, host_after]
    out = s.gen('B', s.prompt['B'] + toks(10))
    need(out['cached_tokens'] >= len(P) + 100, f'live sibling lost KV: {out["cached_tokens"]}')
    s.event('abandon', 'B'); s.event('abandon', 'R')


def case_abandon_during_load(srv, notes):
    s = Session(srv); P = toks(1500)
    s.open('L', P); s.gen('L', P)
    suspend_and_evict(srv, s, 'L', 1500)
    s.event('resume', 'L')
    res = {}
    t = threading.Thread(target=lambda: res.update(out=s.gen('L', P + toks(10), n=200)))
    t.start(); time.sleep(0.05)
    r = s.event('abandon', 'L')
    t.join()
    need('out' in res, 'request failed during load-back + abandon')
    notes['load_cached_host'] = res['out'].get('cached_host_tokens')
    time.sleep(0.5)
    st = stats(srv, check=True)
    notes['abandon_during_load'] = {k: r.get(k) for k in ('deferred_locked_tokens', 'deferred_pending_nodes',
                                                          'reclaimed_tokens', 'reclaimed_host_tokens')}
    need(st['deferred_nodes'] == 0 and st.get('sanity_check') == 'ok', f'deferred/sanity after load race: {st}')


def case_host_exhaustion(srv, notes, cap):
    s = Session(srv); branches = []
    per = int(cap * 0.4)
    for i in range(12):          # 12 x 0.4 cap > device + 2x host
        x = toks(per); b = f'h{i}'
        s.open(b, x); s.gen(b, x, n=4); settle(srv, 0.5); s.event('suspend', b); branches.append((b, x))
    for b, x in branches:
        s.event('resume', b)
        out = s.gen(b, x + toks(4), n=4)
        need(out['completion_tokens'] == 4, f'{b} failed under host pressure')
    for b, _ in branches:
        s.event('abandon', b)


def case_sync_flag(srv, notes):
    s = Session(srv); P = toks(800)
    s.open('R', P); s.gen('R', P)
    suspend_and_evict(srv, s, 'R', 800)
    s.event('resume', 'R')
    out = s.gen('R', P + toks(10))
    st = stats(srv)
    notes['sync_load_waits'] = st['counters'].get('sync_load_waits', 0)
    notes['cached_host'] = out.get('cached_host_tokens')
    need(st['counters'].get('sync_load_waits', 0) >= 1, f'sync flag had no effect: {st["counters"]}')
    s.event('abandon', 'R')


def case_nested_forks(srv, notes):
    """R -> A -> AA: closing the middle branch must keep the prefix its live child still reads."""
    s = Session(srv); P = toks(500)
    s.open('R', P); s.gen('R', P)
    xa = P + toks(300)
    s.fork('A', 'R', P); s.gen('A', xa)
    xaa = xa + toks(200)
    s.fork('AA', 'A', xa); s.gen('AA', xaa)
    r = s.event('abandon', 'A')
    notes['abandon_middle'] = {k: r.get(k) for k in ('reclaimed_tokens', 'skipped_shared', 'candidate_nodes')}
    need(r.get('reclaimed_tokens', 0) < 300, f'A freed the prefix its child AA still uses: {r}')
    again = s.gen('AA', xaa + toks(10))
    need(again['cached_tokens'] >= len(xaa), f'AA lost its prefix after A closed: {again["cached_tokens"]}')
    r = s.event('abandon', 'AA')
    notes['abandon_leaf'] = {k: r.get(k) for k in ('reclaimed_tokens', 'skipped_shared', 'candidate_nodes')}
    need(r.get('reclaimed_tokens', 0) >= 450, f'AA + orphaned A segment not reclaimed: {r}')
    again = s.gen('R', P + toks(5))
    need(again['cached_tokens'] >= len(P), f'root prefix lost: {again["cached_tokens"]}')
    s.event('abandon', 'R')


def _cancelled_generate(srv, sid, branch, ids, n):
    """Tagged streaming request whose client disconnects right after the headers (SGLang aborts it)."""
    import urllib.request
    body = {'input_ids': list(ids), 'stream': True, 'agentcache': {'session_id': sid, 'branch_id': branch},
            'sampling_params': {'temperature': 0, 'max_new_tokens': n, 'ignore_eos': True}}
    req = urllib.request.Request(srv.base + '/generate', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'})
    urllib.request.urlopen(req, timeout=60).close()   # closes the socket: SGLang sees the disconnect


def case_cancel_during_copy(srv, notes):
    """Cancel a request while its prefix is being prefetched/loaded (A1) or prefilled (A0), then close."""
    s = Session(srv); P = toks(1500)
    s.open('C', P); s.gen('C', P)
    if stats(srv).get('host_tier'):        # A1: the cancelled request is loading C back from the host
        suspend_and_evict(srv, s, 'C', 1500)
        s.event('resume', 'C')
    _cancelled_generate(srv, s.sid, 'C', P + toks(10), 400)
    deadline = time.time() + 60
    while time.time() < deadline:            # wait for the aborted request to release its locks
        st = stats(srv)
        if st['protected_tokens'] == 0:
            break
        time.sleep(0.5)
    notes['after_cancel'] = {k: st.get(k) for k in ('protected_tokens', 'deferred_nodes')}
    need(st['protected_tokens'] == 0, f'cancelled request still holds locks: {st}')
    r = s.event('abandon', 'C')
    notes['abandon'] = {k: r.get(k) for k in ('reclaimed_tokens', 'reclaimed_host_tokens',
                                              'deferred_locked_tokens', 'deferred_pending_nodes')}
    time.sleep(0.5)
    st = stats(srv, check=True)
    need(st['deferred_nodes'] == 0 and st.get('sanity_check') == 'ok', f'state after cancel+abandon: {st}')
    s2 = Session(srv); Q = toks(300)
    s2.open('Z', Q); out = s2.gen('Z', Q)
    need(out['completion_tokens'] == 8, 'server unusable after cancellation')
    s2.event('abandon', 'Z')


def case_cascade_close(srv, notes):
    """abandon with cascade=true also closes the branches forked from it (paper §3.3)."""
    s = Session(srv); P = toks(400)
    s.open('R', P); s.gen('R', P)
    xa = P + toks(200); s.fork('A', 'R', P); s.gen('A', xa)
    xaa = xa + toks(200); s.fork('AA', 'A', xa); s.gen('AA', xaa)
    r = s.event('abandon', 'A', cascade=True)
    notes['cascade'] = {k: r.get(k) for k in ('closed_branches', 'reclaimed_tokens', 'candidate_nodes')}
    need(r.get('closed_branches') == 2 and r.get('reclaimed_tokens', 0) >= 400, f'cascade close: {r}')
    try:
        s.gen('AA', xaa + toks(5)); rejected = False
    except urllib.error.HTTPError as e:
        rejected = e.code == 400
    need(rejected, 'request on a cascade-closed child was accepted')
    out = s.gen('R', P + toks(5))
    need(out['cached_tokens'] >= len(P), f'root lost its prefix: {out["cached_tokens"]}')
    s.event('abandon', 'R')


def case_priority_only(srv, notes):
    """Ablation: a closed branch is not freed, only moved to the front of eviction."""
    s = Session(srv); P = toks(500)
    s.open('R', P); s.gen('R', P)
    xa, xb = P + toks(300), P + toks(300)
    s.fork('A', 'R', P); s.gen('A', xa)
    s.fork('B', 'R', P); s.gen('B', xb)
    before = stats(srv)['available_tokens']
    r = s.event('abandon', 'A')
    notes['abandon'] = {k: r.get(k) for k in ('reclaimed_tokens', 'deprioritized_tokens')}
    need(not r.get('reclaimed_tokens') and r.get('deprioritized_tokens', 0) >= 300, f'priority-only abandon: {r}')
    need(stats(srv)['available_tokens'] == before, 'priority-only freed memory on abandon')
    push_out(srv, 300)
    ob = s.gen('B', xb + toks(5))
    need(ob['cached_tokens'] >= len(xb), f'live sibling evicted before the closed branch: {ob["cached_tokens"]}')
    s.event('abandon', 'B'); s.event('abandon', 'R')


def reconcile(srv, baseline):
    reset(srv); time.sleep(0.5)
    st = stats(srv, check=True)
    need(st['available_tokens'] == baseline, f'pool does not reconcile: {st["available_tokens"]} != {baseline}')
    need(st['deferred_nodes'] == 0 and st['branches_open'] == 0, f'state left after reset: {st}')
    need(st.get('sanity_check') == 'ok', f'sanity_check: {st.get("sanity_check")}')
    return st


def run_server(args, name, extra, cases, host_tier, sync=False):
    out = {'server': name, 'cases': {}, 'ok': False}
    srv = None
    try:
        srv = Server(args, name, extra)
        caps = srv.c.request('/agentcache/capabilities')
        out['capabilities'] = caps
        need(caps['physical_reclamation'] and caps['exact_context'] and caps['schema'] == 1, f'capabilities {caps}')
        need(caps['host_tier'] == host_tier and caps['sync_transfers'] == sync
             and caps.get('priority_only') == ('--agentcache-priority-only' in extra), f'tier/sync/priority flags {caps}')
        need(caps['patch_commit'] == patch_id(), 'server runs a different plugin build')
        srv.c.generate(toks(64), 4)   # warm-up, untagged
        reset(srv); time.sleep(0.5)
        baseline = stats(srv)['available_tokens']
        out['baseline_available_tokens'] = baseline
        for case in cases:
            notes, t0 = {}, time.time()
            try:
                case(srv, notes)
                status = 'pass'
            except Fail as e:
                status, notes['error'] = 'FAIL', str(e)
            except Exception as e:
                status, notes['error'] = 'ERROR', f'{type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}'
            notes['seconds'] = round(time.time() - t0, 1)
            try:
                notes['reconcile'] = {k: v for k, v in reconcile(srv, baseline).items() if k != 'counters'}
            except Exception as e:
                status = 'FAIL' if status == 'pass' else status
                notes['reconcile_error'] = str(e)
            out['cases'][case.__name__] = {'status': status, **notes}
            print(f'[{name}] {case.__name__}: {status} {notes.get("error", "")}', flush=True)
        out['ok'] = all(v['status'] == 'pass' for v in out['cases'].values())
    except Exception as e:
        out['error'] = f'{type(e).__name__}: {e}'
        print(f'[{name}] server error: {e}', flush=True)
    finally:
        if srv is not None:
            srv.stop()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--out', default=str(ROOT / 'provenance/agentcache_acceptance.json'))
    ap.add_argument('--port', type=int, default=int(os.environ.get('AGENTCACHE_PORT') or 31000))
    ap.add_argument('--logdir', default=str(ROOT / 'logs'))
    ap.add_argument('--cap', type=int, default=6000, help='KV token cap (small, so LRU also runs)')
    ap.add_argument('--only', default='', help='comma list of servers: a0,a1,a1sync,a0prio')
    args = ap.parse_args()
    Path(args.logdir).mkdir(exist_ok=True)
    global CAP
    cap = CAP = args.cap
    hic = ['--enable-hierarchical-cache', '--hicache-ratio', '2.0', '--hicache-write-policy', 'write_through',
           '--hicache-io-backend', 'kernel']
    a0 = [case_shared_root, case_parent_closes, case_duplicates, case_abandon_running,
          lambda s, n: case_lru_then_abandon(s, n, cap), case_split_after_fork, case_generated_differs,
          case_same_suffix, case_close_reopen, case_many_cycles, case_missing_close,
          case_nested_forks, case_cancel_during_copy, case_cascade_close]
    a0[4].__name__ = 'case_lru_then_abandon'
    a1 = [case_shared_root, case_parent_closes, case_abandon_running, case_split_after_fork,
          case_many_cycles, case_suspend_resume, case_suspend_no_pressure, case_abandon_host_only,
          case_abandon_during_load,
          case_nested_forks, case_cancel_during_copy, lambda s, n: case_host_exhaustion(s, n, cap)]
    a1[-1].__name__ = 'case_host_exhaustion'
    plan = [('a0', ['--max-total-tokens', str(cap)], a0, False, False),
            ('a1', ['--max-total-tokens', str(cap)] + hic, a1, True, False),
            ('a1sync', ['--max-total-tokens', str(cap)] + hic + ['--agentcache-sync-transfers'],
             [case_suspend_resume, case_sync_flag], True, True),
            ('a0prio', ['--max-total-tokens', str(cap), '--agentcache-priority-only'],
             [case_priority_only], False, False)]
    only = {x for x in args.only.split(',') if x}
    result = {'patch_commit': patch_id(), 'started_unix': time.time(), 'cap_tokens': cap,
              'model': args.model, 'servers': []}
    for name, extra, cases, host, sync in plan:
        if only and name not in only:
            continue
        result['servers'].append(run_server(args, name, extra, cases, host, sync))
        Path(args.out).write_text(json.dumps(result, indent=2) + '\n')
    result['all_pass'] = bool(result['servers']) and all(s['ok'] for s in result['servers']) and not only
    Path(args.out).write_text(json.dumps(result, indent=2) + '\n')
    if result['all_pass']:
        (ROOT / 'provenance/agentcache_patch.txt').write_text(patch_id() + '\n')
        print('ALL PASS; pinned', patch_id())
    else:
        print('NOT all pass; patch not pinned')
    return 0 if result['all_pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
