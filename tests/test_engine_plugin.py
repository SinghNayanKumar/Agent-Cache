"""CPU tests for the pure parts of the SGLang plugin (engine/agentcache_sglang):
request tags, logical event validation and branch->node ownership. The
physical part runs only inside SGLang and is covered by engine/acceptance.py."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from agentcache_sglang import tags, patch_id  # noqa: E402
from agentcache_sglang.logical import LogicalRegistry  # noqa: E402
from agentcache_sglang.ownership import Ownership, LIVE, SUSPENDED  # noqa: E402


class FakeTree:
    """Node-id tree with SGLang's split rule: a split inserts a new parent and
    the child keeps its id."""

    def __init__(self):
        self.parents = {0: None}
        self.next = 1

    def add(self, parent):
        n = self.next; self.next += 1
        self.parents[n] = parent
        return n

    def chain(self, parent, k):
        out = []
        for _ in range(k):
            parent = self.add(parent); out.append(parent)
        return out

    def split(self, child):
        mid = self.add(self.parents[child])
        self.parents[child] = mid
        return mid

    def remove(self, n):
        assert not any(p == n for p in self.parents.values())
        del self.parents[n]

    def alive(self, n): return n in self.parents
    def parent(self, n): return self.parents.get(n)
    def is_root(self, n): return n == 0

    def path(self, n):
        out = []
        while n not in (None, 0):
            out.append(n); n = self.parents[n]
        return tuple(reversed(out))


class Tags(unittest.TestCase):
    def test_roundtrip_and_unique(self):
        a, b = tags.encode('task/1', 'b.0'), tags.encode('task/1', 'b.0')
        self.assertNotEqual(a, b)
        self.assertEqual(tags.parse(a), ('task/1', 'b.0'))
        self.assertEqual(tags.parse('prefix-' + a), ('task/1', 'b.0'))

    def test_untagged(self):
        for rid in (None, 7, 'abc', 'ac1.', 'ac1.!!!.x', 'ac1.e30.x'):
            self.assertIsNone(tags.parse(rid))

    def test_patch_id_stable(self):
        self.assertEqual(patch_id(), patch_id())
        self.assertTrue(patch_id().startswith('sha256:'))


def ev(i, op, branch, **kw):
    return {'session_id': 's', 'id': i, 'op': op, 'branch': branch,
            'depends_on': [i - 1] if i else [], **kw}


class Logical(unittest.TestCase):
    def setUp(self):
        self.r = LogicalRegistry()

    def ok(self, e):
        st, info = self.r.check_event(e)
        self.assertEqual(st, 'ok', info)
        self.r.commit_event(e, {'success': True, 'ack_event_id': e['id']})

    def test_manifest_semantics(self):
        self.ok(ev(0, 'open', 'root', input_ids=[1, 2, 3]))
        self.assertIsNone(self.r.tag_request('s', 'root', [1, 2, 3, 4]))
        # Event 1 was a request: lifecycle ids skip it but dependencies may name it.
        self.ok(ev(2, 'fork', 'c', parent='root', input_ids=[1, 2, 3]))
        self.assertEqual(self.r.check_event(ev(3, 'fork', 'd', parent='root', input_ids=[1, 9]))[0], 'error')
        self.assertIsNotNone(self.r.tag_request('s', 'c', [1, 2]))          # not an append
        self.ok(ev(3, 'suspend', 'c'))
        self.assertIsNotNone(self.r.tag_request('s', 'c', [1, 2, 3, 5]))    # suspended
        self.ok(ev(4, 'resume', 'c'))
        self.assertIsNone(self.r.tag_request('s', 'c', [1, 2, 3, 5]))
        self.ok(ev(5, 'abandon', 'root'))
        self.assertIsNone(self.r.tag_request('s', 'c', [1, 2, 3, 5, 6]))    # child survives parent close
        self.assertIsNotNone(self.r.tag_request('s', 'root', [1, 2, 3, 4, 5]))

    def test_duplicates_and_stale(self):
        e = ev(0, 'open', 'root', input_ids=[1])
        self.ok(e)
        st, info = self.r.check_event(dict(e))
        self.assertEqual(st, 'duplicate'); self.assertEqual(info['ack_event_id'], 0)
        self.assertEqual(self.r.check_event(dict(e, input_ids=[2]))[0], 'error')   # conflicting duplicate
        self.ok(ev(3, 'abandon', 'root'))
        self.assertEqual(self.r.check_event(ev(2, 'suspend', 'root'))[0], 'error')  # stale id
        self.assertEqual(self.r.check_event(ev(4, 'abandon', 'nope'))[0], 'error')  # unknown handle
        self.ok(ev(4, 'abandon', 'root'))                                            # repeat close is safe
        self.assertEqual(self.r.check_event(ev(5, 'open', 'root', input_ids=[1]))[0], 'error')  # reuse
        self.assertEqual(self.r.check_event(dict(ev(6, 'open', 'x', input_ids=[1]), depends_on=[7]))[0], 'error')

    def test_cascade_close(self):
        self.ok(ev(0, 'open', 'root', input_ids=[1, 2]))
        self.ok(ev(1, 'fork', 'a', parent='root', input_ids=[1, 2]))
        self.ok(ev(2, 'fork', 'aa', parent='a', input_ids=[1, 2]))
        self.ok(ev(3, 'fork', 'b', parent='root', input_ids=[1]))
        self.assertEqual(self.r.descendants('s', 'a'), ['aa'])
        self.assertEqual(sorted(self.r.descendants('s', 'root')), ['a', 'aa', 'b'])
        self.assertEqual(self.r.check_event(ev(4, 'abandon', 'a', cascade='yes'))[0], 'error')
        e = ev(4, 'abandon', 'a', cascade=True)
        self.assertEqual(self.r.check_event(e)[0], 'ok')
        self.r.commit_event(e, {'success': True}, also_close=self.r.descendants('s', 'a'))
        self.assertIsNotNone(self.r.tag_request('s', 'aa', [1, 2, 3]))      # closed with its parent
        self.assertIsNone(self.r.tag_request('s', 'b', [1, 5]))              # sibling untouched
        self.ok(ev(5, 'abandon', 'root'))                                    # default: no cascade
        self.assertIsNone(self.r.tag_request('s', 'b', [1, 5, 6]))

    def test_sessions_are_separate(self):
        self.ok(ev(0, 'open', 'root', input_ids=[1]))
        other = dict(ev(0, 'open', 'root', input_ids=[1]), session_id='t')
        self.assertEqual(self.r.check_event(other)[0], 'ok')
        self.r.reset()
        self.assertEqual(self.r.check_event(ev(0, 'open', 'root', input_ids=[1]))[0], 'ok')


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        self.t = FakeTree()
        self.o = Ownership(self.t)

    def test_shared_root_survives_child_close(self):
        shared = self.t.chain(0, 2)
        a = self.t.chain(shared[-1], 2); b = self.t.chain(shared[-1], 2)
        self.o.open('A'); self.o.record('A', self.t.path(a[-1]))
        self.o.open('B', self.t.path(shared[-1])); self.o.record('B', self.t.path(b[-1]))
        self.assertEqual(self.o.abandon('B'), [b[1], b[0]])     # deepest first, prefix kept
        self.assertEqual(self.o.abandon('A'), [a[1], a[0], shared[1], shared[0]])

    def test_parent_closes_while_child_lives(self):
        shared = self.t.chain(0, 2)
        own_p = self.t.chain(shared[-1], 1)
        self.o.open('P'); self.o.record('P', self.t.path(own_p[-1]))
        self.o.open('C', self.t.path(shared[-1]))
        self.assertEqual(self.o.abandon('P'), [own_p[0]])
        self.assertEqual(self.o.abandon('C'), [shared[1], shared[0]])

    def test_split_after_fork_is_seen(self):
        n = self.t.chain(0, 1)[0]
        self.o.open('A'); self.o.record('A', self.t.path(n))
        mid = self.t.split(n)                       # another branch's insert split A's node
        other = self.t.add(mid)
        self.o.open('B'); self.o.record('B', self.t.path(other))
        self.assertEqual(self.o.abandon('A'), [n])  # mid is shared with B
        self.assertEqual(self.o.abandon('B'), [other, mid])

    def test_stale_reference_after_lru(self):
        n = self.t.chain(0, 3)
        self.o.open('A'); self.o.record('A', self.t.path(n[-1]))
        self.t.remove(n[2]); self.t.remove(n[1])    # LRU already took the tail
        self.assertEqual(self.o.abandon('A'), [n[0]])

    def test_orphan_request_goes_to_deferred(self):
        n = self.t.chain(0, 2)
        self.o.open('A')
        self.assertEqual(self.o.abandon('A'), [])
        self.assertEqual(self.o.record('A', self.t.path(n[-1])), 'orphan')
        self.assertEqual(self.o.retry_candidates(), [n[1], n[0]])
        self.assertEqual(self.o.record('ghost', (n[0],)), 'untracked')

    def test_deferred_respects_live_branches(self):
        n = self.t.chain(0, 2)
        self.o.open('A'); self.o.abandon('A'); self.o.record('A', self.t.path(n[-1]))
        self.o.open('B'); self.o.record('B', (n[0],))
        self.assertEqual(self.o.retry_candidates(), [n[1]])

    def test_suspend_candidates_ignore_other_suspended(self):
        shared = self.t.chain(0, 1)
        a = self.t.add(shared[0]); b = self.t.add(shared[0])
        self.o.open('A'); self.o.record('A', self.t.path(a))
        self.o.open('B'); self.o.record('B', self.t.path(b))
        self.o.set_state('B', SUSPENDED)
        self.assertEqual(self.o.suspend_candidates('A'), [a, shared[0]])
        self.o.set_state('B', LIVE)
        self.assertEqual(self.o.suspend_candidates('A'), [a])

    def test_many_cycles_reconcile(self):
        root = self.t.chain(0, 1)
        self.o.open('R'); self.o.record('R', self.t.path(root[0]))
        freed = []
        for i in range(50):
            leaf = self.t.chain(root[0], 2)
            self.o.open(i, self.t.path(root[0])); self.o.record(i, self.t.path(leaf[-1]))
            got = self.o.abandon(i)
            self.assertEqual(got, [leaf[1], leaf[0]])
            for x in got:
                self.t.remove(x)
            freed += got
        self.assertEqual(len(freed), 100)
        self.assertEqual(self.o.abandon('R'), [root[0]])
        self.assertEqual(self.o.branches, {})


if __name__ == '__main__':
    unittest.main()
