"""Logical handle registry, kept in the HTTP process (pure Python, no SGLang import).

Every lifecycle event and every tagged /generate passes through this process,
so it is the natural place to validate them before anything reaches the
scheduler. The semantics mirror agentcache.traces.validate (the manifest
contract): monotonic event ids per session, identical duplicates are
idempotent, conflicting duplicates and old unseen ids are rejected, a fork must
be an exact prefix of its parent's submitted checkpoint, and a request must
append to its branch's previous *submitted* prompt (not to generated text).
Physical state lives in the scheduler (ownership.py / cache.py).
"""
import hashlib
import json

OPS = ('open', 'fork', 'suspend', 'resume', 'abandon')


def _digest(event) -> str:
    return hashlib.sha256(json.dumps(event, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _tokens_ok(x) -> bool:
    return isinstance(x, list) and bool(x) and all(type(t) is int and t >= 0 for t in x)


class _Session:
    __slots__ = ('last_id', 'seen', 'branches', 'closed', 'parents')

    def __init__(self):
        self.last_id = -1
        self.seen = {}        # event id -> (digest, response)
        self.branches = {}    # branch -> {'tokens': [...], 'state': 'active'|'suspended'}
        self.closed = set()
        self.parents = {}     # branch -> parent branch (forks), kept after close


class LogicalRegistry:
    def __init__(self):
        self.sessions = {}

    def reset(self):
        self.sessions.clear()

    def check_event(self, ev):
        """('duplicate', stored_response) | ('error', message) | ('ok', None)."""
        if not isinstance(ev, dict):
            return 'error', 'event must be a JSON object'
        sid, eid, op, branch = ev.get('session_id'), ev.get('id'), ev.get('op'), ev.get('branch')
        if not isinstance(sid, str) or not sid:
            return 'error', 'missing session_id'
        if type(eid) is not int or eid < 0:
            return 'error', 'event id must be a nonnegative integer'
        if op not in OPS:
            return 'error', f'unknown op {op!r}'
        if not isinstance(branch, str) or not branch:
            return 'error', 'missing branch'
        s = self.sessions.get(sid)
        if s is not None and eid in s.seen:
            d, response = s.seen[eid]
            if d == _digest(ev):
                return 'duplicate', response
            return 'error', f'conflicting duplicate of event {eid}'
        if s is not None and eid <= s.last_id:
            return 'error', f'stale event id {eid} (last accepted {s.last_id})'
        # Manifest ids also number the request events, which reach the engine as
        # tagged /generate calls without an id, so a dependency can only be
        # checked for not pointing forward.
        deps = ev.get('depends_on', [])
        if not isinstance(deps, list) or any(type(d) is not int or d >= eid for d in deps):
            return 'error', 'forward or malformed dependency'
        branches = s.branches if s is not None else {}
        closed = s.closed if s is not None else set()
        if op == 'open':
            if branch in branches or branch in closed:
                return 'error', f'branch {branch!r} reused'
            if not _tokens_ok(ev.get('input_ids')):
                return 'error', 'open needs the exact token prefix'
        elif op == 'fork':
            parent = ev.get('parent')
            if branch in branches or branch in closed or parent not in branches:
                return 'error', 'invalid fork handle'
            tokens = ev.get('input_ids')
            if not _tokens_ok(tokens):
                return 'error', 'fork needs the exact token prefix'
            if branches[parent]['tokens'][:len(tokens)] != tokens:
                return 'error', 'fork prefix mismatch'
        elif op in ('suspend', 'resume'):
            if branch not in branches:
                return 'error', f'unknown handle {branch!r}'
        elif op == 'abandon':
            if branch not in branches and branch not in closed:
                return 'error', f'unknown handle {branch!r}'
            if not isinstance(ev.get('cascade', False), bool):
                return 'error', 'cascade must be true or false'
        return 'ok', None

    def descendants(self, session_id, branch):
        """Open branches forked (transitively) from `branch`, parents before children."""
        s = self.sessions.get(session_id)
        if s is None:
            return []
        out, frontier = [], [branch]
        while frontier:
            p = frontier.pop(0)
            kids = [b for b, par in s.parents.items() if par == p]
            frontier += kids
            out += [b for b in kids if b in s.branches]
        return out

    def is_repeat_close(self, ev) -> bool:
        s = self.sessions.get(ev['session_id'])
        return ev['op'] == 'abandon' and s is not None and ev['branch'] in s.closed

    def commit_event(self, ev, response, also_close=()):
        s = self.sessions.setdefault(ev['session_id'], _Session())
        s.last_id = ev['id']
        s.seen[ev['id']] = (_digest(ev), response)
        op, branch = ev['op'], ev['branch']
        if op in ('open', 'fork'):
            s.branches[branch] = {'tokens': list(ev['input_ids']), 'state': 'active'}
            if op == 'fork':
                s.parents[branch] = ev['parent']
        elif op == 'suspend':
            s.branches[branch]['state'] = 'suspended'
        elif op == 'resume':
            s.branches[branch]['state'] = 'active'
        elif op == 'abandon':
            for b in (branch, *also_close):   # also_close: descendants of a cascade close
                if b in s.branches:
                    del s.branches[b]
                    s.closed.add(b)

    def tag_request(self, session_id, branch_id, input_ids):
        """Validate a tagged /generate and record its submitted prompt. Returns an error or None."""
        if not isinstance(session_id, str) or not isinstance(branch_id, str):
            return 'agentcache tag needs string session_id and branch_id'
        s = self.sessions.get(session_id)
        b = s.branches.get(branch_id) if s is not None else None
        if b is None:
            return f'unknown handle {session_id!r}/{branch_id!r}'
        if b['state'] != 'active':
            return 'resume the suspended branch before requesting'
        if not _tokens_ok(input_ids):
            return 'tagged requests need input_ids (exact token prefix)'
        if input_ids[:len(b['tokens'])] != b['tokens']:
            return 'request is not an append of the branch checkpoint; fork first'
        b['tokens'] = list(input_ids)
        return None
