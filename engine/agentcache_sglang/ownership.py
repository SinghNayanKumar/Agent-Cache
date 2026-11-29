"""Branch -> radix-node ownership (scheduler process; pure Python, no SGLang import).

Ownership is stored as reverse links to physical tree nodes, never as copies
of token prefixes: each branch keeps the node-id paths (root side first) that
its finished requests were committed under, plus the node its fork/open prefix
matched. Node ids come from SGLang's arena counter and are never reused, so a
reference to a node that LRU eviction already removed is detected as stale
instead of freeing a recycled allocation.

What a branch owns is recomputed by walking parent links from the deepest
node of each path that still exists. A radix split inserts a new parent while
the child keeps its id, so walks see split fragments without any bookkeeping.

The tree adapter must provide: alive(nid), parent(nid) (None at the root),
is_root(nid).
"""
LIVE, SUSPENDED = 'live', 'suspended'


class Branch:
    __slots__ = ('state', 'paths')

    def __init__(self):
        self.state = LIVE
        self.paths = []


class Ownership:
    def __init__(self, tree):
        self.tree = tree
        self.reset()

    def reset(self):
        self.branches = {}
        self.closed = set()
        self.deferred = set()   # node ids waiting for a lock / copy to finish

    # -- registration ---------------------------------------------------------
    def open(self, key, anchor_path=()):
        b = Branch()
        if anchor_path:
            b.paths.append(tuple(anchor_path))
        self.branches[key] = b

    def record(self, key, path):
        """A finished request of `key` committed its KV under `path`."""
        if not path:
            return 'empty'
        b = self.branches.get(key)
        if b is not None:
            b.paths.append(tuple(path))
            return 'owned'
        if key in self.closed:   # a request was still running when its branch was abandoned
            self.deferred.update(path)
            return 'orphan'
        return 'untracked'

    def set_state(self, key, state):
        self.branches[key].state = state

    # -- queries ----------------------------------------------------------------
    def walk(self, path):
        """Existing nodes from the deepest surviving node of `path` up to (not incl.) the root."""
        n = next((x for x in reversed(path) if self.tree.alive(x)), None)
        while n is not None and not self.tree.is_root(n):
            yield n
            n = self.tree.parent(n)

    def protected(self, exclude=None, states=(LIVE, SUSPENDED)):
        prot = set()
        for k, b in self.branches.items():
            if k == exclude or b.state not in states:
                continue
            for p in b.paths:
                for n in self.walk(p):
                    if n in prot:
                        break
                    prot.add(n)
        return prot

    def depth(self, nid):
        d = 0
        while nid is not None and not self.tree.is_root(nid):
            d += 1
            nid = self.tree.parent(nid)
        return d

    def exclusive(self, key, protected):
        """Nodes reachable through `key` but not through `protected`, deepest first."""
        b = self.branches.get(key)
        out = {}
        for p in (b.paths if b is not None else ()):
            for n in self.walk(p):
                if n in protected:
                    break
                out[n] = None
        return sorted(out, key=self.depth, reverse=True)

    # -- lifecycle ----------------------------------------------------------------
    def abandon(self, key):
        """Close `key`: return its exclusively owned nodes plus retry-able deferred ones, deepest first.
        Only `key`'s references are dropped; children forked from it keep their own paths."""
        if key not in self.branches:
            return []
        prot = self.protected(exclude=key)
        cands = self.exclusive(key, prot)
        del self.branches[key]
        self.closed.add(key)
        return cands

    def retry_candidates(self):
        """Deferred nodes that still exist and that no live or suspended branch reaches."""
        if not self.deferred:
            return []
        prot = self.protected()
        keep = [n for n in self.deferred if self.tree.alive(n) and n not in prot]
        self.deferred = set(keep)
        return sorted(keep, key=self.depth, reverse=True)

    def suspend_candidates(self, key):
        """Nodes only `key` (or other suspended branches) reach: preferred to leave the device."""
        return self.exclusive(key, self.protected(exclude=key, states=(LIVE,)))
