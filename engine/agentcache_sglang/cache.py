"""AgentCacheRadixCache: the physical side of A0 (device) and A1 (device + host tier).

Selected with ``--radix-cache-backend agentcache``; with
``--enable-hierarchical-cache`` SGLang's own init_hicache attaches the host tier
(A1). The policy never bypasses SGLang's allocator or tree invariants: every
free goes through the tree core's own leaf operations (evict_device_leaf,
demote, _evict_host_leaf) and every result is drained with
_apply_eviction_result, exactly as native LRU eviction does. A node that is
locked by a running request, or whose host copy is still in flight, is never
touched: it is deferred and retried when a request releases its lock.

Order under memory pressure (paper §3.4): abandoned state is freed at once on
abandon; a suspended branch's exclusive nodes (A1) become the first candidates of
SGLang's own eviction, so when the GPU fills up they are moved to the host tier
(write-through keeps a host copy) before any live node is touched; the remaining
nodes follow the engine's normal LRU. The preference is expressed through the
nodes' last_access_time (the LRU key), offset below every real timestamp and
restored on resume. --agentcache-priority-only (ablation) closes branches the
same way but never frees them: their nodes only go to the front of eviction.
"""
import logging
import dataclasses
import os
import time
from array import array
from collections import Counter, defaultdict

from sglang.srt.mem_cache.unified_radix_cache import UnifiedRadixCache
from sglang.srt.mem_cache.unified_cache.unified_tree_core_interface import EvictDeviceLeafResult
from sglang.srt.mem_cache.unified_cache.component_type import ComponentType
from sglang.srt.mem_cache.base_prefix_cache import MatchPrefixParams
from sglang.srt.mem_cache.radix_cache import RadixKey

from . import tags
from .ownership import Ownership, LIVE, SUSPENDED

log = logging.getLogger('agentcache')
FULL = ComponentType.FULL
# Offset below every real LRU timestamp (a monotonic counter): level 1 = suspended,
# level 2 = closed under --agentcache-priority-only (evicted before suspended state).
PRIO_OFFSET = 1e12


class _TreeView:
    """Node-id view of the tree core used by Ownership."""

    def __init__(self, core):
        self.core = core

    def alive(self, nid):
        return nid in self.core._node_arena

    def parent(self, nid):
        n = self.core._node_arena.get(nid)
        p = n.parent if n is not None else None
        return p.id if p is not None else None

    def is_root(self, nid):
        return nid == self.core.root_node.id


class AgentCacheRadixCache(UnifiedRadixCache):

    def __init__(self, params, *args, **kwargs):
        # The plugin reads node state (node arena, parent links, last_access_time) of SGLang's
        # Python TreeCore; the default Rust TreeCore keeps it in Rust. Force Python here; paired
        # runs set SGLANG_UNIFIED_RADIX_TREE_CORE_BACKEND=python so the baselines match.
        if getattr(params, 'tree_core_backend', None) != 'python':
            params = dataclasses.replace(params, tree_core_backend='python')
        super().__init__(params, *args, **kwargs)

    # -- lazily built state (the base __init__ calls reset()) -------------------
    def _ac(self):
        st = self.__dict__.get('_ac_state')
        if st is None:
            st = self.__dict__['_ac_state'] = {
                'own': Ownership(_TreeView(self.tree_core)),
                'counters': Counter(),
                'prio': {},            # node id -> (original last_access_time, level)
                'bytes_per_token': None,
            }
        return st

    @property
    def ac_own(self) -> Ownership:
        return self._ac()['own']

    @property
    def ac_counters(self) -> Counter:
        return self._ac()['counters']

    @property
    def ac_host_tier(self) -> bool:
        return self.cache_controller is not None

    @property
    def ac_sync_transfers(self) -> bool:
        return os.environ.get('AGENTCACHE_SYNC_TRANSFERS') == '1'

    @property
    def ac_priority_only(self) -> bool:
        return os.environ.get('AGENTCACHE_PRIORITY_ONLY') == '1'

    def reset(self) -> None:
        super().reset()
        st = self.__dict__.get('_ac_state')
        if st is not None:
            st['own'] = Ownership(_TreeView(self.tree_core))
            st['counters'].clear()
            st['prio'].clear()

    # -- byte accounting --------------------------------------------------------
    def _bytes_per_token(self):
        st = self._ac()
        if st['bytes_per_token'] is None:
            bpt = 0
            try:
                alloc = self.token_to_kv_pool_allocator
                kv = alloc.get_kvcache()
                sizes = kv.get_kv_size_bytes()
                total = sum(sizes) if isinstance(sizes, (tuple, list)) else int(sizes)
                bpt = int(total // max(1, getattr(kv, 'size', 0) or alloc.size))
            except Exception:
                bpt = 0
            if not bpt and self.cache_controller is not None:
                bpt = int(getattr(self.cache_controller.mem_pool_host, 'size_per_token', 0) or 0)
            st['bytes_per_token'] = bpt
        return st['bytes_per_token']

    def _host_bytes_per_token(self):
        if self.cache_controller is None:
            return 0
        return int(getattr(self.cache_controller.mem_pool_host, 'size_per_token', 0) or self._bytes_per_token())

    # -- hooks into SGLang's own request flow -------------------------------------
    def checkpoint_into_tree(self, req, *, up_to, **kwargs):
        super().checkpoint_into_tree(req, up_to=up_to, **kwargs)
        tag = tags.parse(getattr(req, 'rid', None))
        if tag is None or self.disable:
            return
        nid = getattr(req, 'last_node', None)
        path = self._path_to_root(nid)
        status = self.ac_own.record(tag, path)
        self.ac_counters['record_' + status] += 1

    def on_release(self, req, *, checkpointed):
        super().on_release(req, checkpointed=checkpointed)
        if self.ac_own.deferred:
            # The request's lock is gone: nodes deferred because it held them can go now.
            self._reclaim(self.ac_own.retry_candidates(), reason='retry')

    def check_hicache_events(self) -> None:
        super().check_hicache_events()
        self._retry_after_transfer()

    def _retry_after_transfer(self):
        """Nodes deferred while a write-through/load-back copy was in flight (A1: a request's
        finish starts the copy of its new nodes) become reclaimable when the copy completes;
        on_release came too early for them. Retry when a candidate is ready."""
        st = self.__dict__.get('_ac_state')
        if st is None or not st['own'].deferred or self.__dict__.get('_ac_in_retry'):
            return
        now = time.monotonic()
        if now - self.__dict__.get('_ac_last_retry', 0.0) < 0.02:
            return
        self.__dict__['_ac_last_retry'] = now
        core = self.tree_core
        def ready(nid):
            n = core._node_arena.get(nid)
            return n is None or (n.write_through_pending_id is None and n.load_back_pending_id is None
                                 and not any(cd.lock_ref > 0 for cd in n.component_data))
        cands = self.ac_own.retry_candidates()
        if any(ready(nid) for nid in cands):
            self.__dict__['_ac_in_retry'] = True
            try:
                self._reclaim(cands, reason='retry')
            finally:
                self.__dict__['_ac_in_retry'] = False

    def _path_to_root(self, nid):
        view = self.ac_own.tree
        if not isinstance(nid, int) or not view.alive(nid):
            return ()
        out = []
        while nid is not None and not view.is_root(nid):
            out.append(nid)
            nid = view.parent(nid)
        return tuple(reversed(out))

    def _anchor(self, ids):
        """Deepest node already holding a prefix of `ids` (registered as the branch's base)."""
        if not ids or self.disable:
            return ()
        key = RadixKey(array('q', ids))
        ps = int(getattr(self, 'page_size', 1) or 1)
        if ps > 1:
            key = key.page_aligned(ps)
        res = self.tree_core.match_prefix(MatchPrefixParams(key=key))
        self._apply_cache_actions(res.cache_actions)
        nid = None
        for attr in ('last_host_node', 'last_device_node'):
            v = getattr(res, attr, None)
            if isinstance(v, int) and self.ac_own.tree.alive(v):
                nid = v
                if attr == 'last_host_node':
                    break
        return self._path_to_root(nid)

    # -- physical operations --------------------------------------------------------
    def _poll_transfers(self):
        if self.cache_controller is not None:
            self.writing_check()
            self.loading_check()

    def _reclaim(self, nids, reason):
        """Free each candidate node's device KV and (A1) host KV, deepest first."""
        out = defaultdict(int)
        if not nids:
            return out
        self._poll_transfers()
        own, core = self.ac_own, self.tree_core
        for nid in nids:
            node = core._node_arena.get(nid)
            if node is None:
                out['stale_refs'] += 1
                own.deferred.discard(nid)
                continue
            if node.write_through_pending_id is not None or node.load_back_pending_id is not None:
                out['deferred_pending_nodes'] += 1
                own.deferred.add(nid)
                continue
            freed_any = False
            if not node.evicted:
                if any(cd.lock_ref > 0 for cd in node.component_data):
                    out['deferred_locked_tokens'] += len(node.key) if node.key is not None else 0
                    own.deferred.add(nid)
                    continue
                if not core._is_device_leaf(node):
                    out['skipped_shared'] += 1   # a child on device belongs to someone else
                    own.deferred.discard(nid)
                    continue
                res = core.evict_device_leaf(nid, False)
                self._apply_eviction_result(res)
                if res.backup_kv is None:
                    out['reclaimed_tokens'] += res.tracker.get(FULL, 0)
                    freed_any = True
            node = core._node_arena.get(nid)
            if self.ac_host_tier and node is not None and node.evicted and node.backuped:
                if node.load_back_pending_id is None and core._is_host_leaf(node):
                    res = EvictDeviceLeafResult()
                    core._evict_host_leaf(node, res.tracker, res.device_frees, res.host_frees,
                                          res.cache_actions)
                    self._apply_eviction_result(res)
                    out['reclaimed_host_tokens'] += res.tracker.get(FULL, 0)
                    freed_any = True
                elif node.children:
                    out['skipped_shared'] += 1
            if freed_any or core._node_arena.get(nid) is None:
                own.deferred.discard(nid)
            out['reclaimed_nodes'] += int(freed_any)
        out['reclaimed_bytes'] = out['reclaimed_tokens'] * self._bytes_per_token()
        out['reclaimed_host_bytes'] = out['reclaimed_host_tokens'] * self._host_bytes_per_token()
        c = self.ac_counters
        for k, v in out.items():
            c[f'{reason}_{k}'] += v
        return out

    def _deprioritize(self, nids, level):
        """Put nodes in front of SGLang's LRU eviction (device and host heaps)."""
        prio, core, out = self._ac()['prio'], self.tree_core, defaultdict(int)
        for nid in nids:
            node = core._node_arena.get(nid)
            if node is None:
                continue
            old = prio.get(nid)
            if old is not None and node.last_access_time < 0:
                if old[1] >= level:
                    continue
                orig = old[0]
            else:
                orig = node.last_access_time
            prio[nid] = (orig, level)
            node.last_access_time = orig - level * PRIO_OFFSET
            out['deprioritized_nodes'] += 1
            out['deprioritized_tokens'] += len(node.key) if node.key is not None else 0
        return out

    def _restore_priority(self, nids):
        prio, core, n = self._ac()['prio'], self.tree_core, 0
        for nid in nids:
            old = prio.pop(nid, None)
            node = core._node_arena.get(nid)
            if old is not None and node is not None and node.last_access_time < 0:
                node.last_access_time = old[0]   # a request touching it meanwhile already reset it
                n += 1
        for nid in [x for x in prio if x not in core._node_arena]:
            del prio[nid]
        return n

    def ready_to_load_host_cache(self):
        producer = super().ready_to_load_host_cache()
        if self.ac_sync_transfers and self.cache_controller is not None and producer is not None and producer >= 0:
            q = self.cache_controller.ack_load_queue
            if q:
                q[-1].finish_event.synchronize()
                self.ac_counters['sync_load_waits'] += 1
        return producer

    # -- lifecycle event entry point (scheduler thread, between batches) -------------
    def ac_event(self, ev):
        t0 = time.perf_counter()
        key = (ev['session_id'], ev['branch'])
        own, op = self.ac_own, ev['op']
        c = self.ac_counters
        out = {'success': True, 'ack_event_id': ev['id'], 'op': op}
        if op == 'open':
            own.open(key, self._anchor(ev.get('input_ids') or []))
        elif op == 'fork':
            own.open(key, self._anchor(ev.get('input_ids') or []))
        elif op == 'suspend':
            if key in own.branches:
                own.set_state(key, SUSPENDED)
                if self.ac_host_tier:   # recoverable on the host: first to leave the GPU under pressure
                    d = self._deprioritize(own.suspend_candidates(key), 1)
                    out.update(d)
                    for k, v in d.items():
                        c[f'suspend_{k}'] += v
        elif op == 'resume':
            if key in own.branches:
                own.set_state(key, LIVE)   # residency is restored by the native load-back on the next request
                b = own.branches[key]
                out['restored_nodes'] = self._restore_priority({n for p in b.paths for n in own.walk(p)})
        elif op == 'abandon':
            keys = [key] + [(ev['session_id'], x) for x in ev.get('also_close') or []]
            repeat = key not in own.branches
            cands = []
            for k in reversed(keys):   # descendants (cascade) first
                cands += own.abandon(k)
            out['candidate_nodes'] = len(cands)
            out['closed_branches'] = len(keys)
            if self.ac_priority_only:  # ablation: lifecycle knowledge only as eviction order
                d = self._deprioritize(list(dict.fromkeys(cands)), 2)
                out.update(d)
                for k, v in d.items():
                    c[f'abandon_{k}'] += v
            else:
                retry = own.retry_candidates()
                out.update(self._reclaim(list(dict.fromkeys(cands + retry)), reason='abandon'))
            out['logical_closed'] = True
            out['repeat_close'] = repeat
        c[f'event_{op}'] += 1
        out['physical_ms'] = (time.perf_counter() - t0) * 1e3
        return out

    def ac_stats(self, check=False):
        self._poll_transfers()
        self.__dict__['_ac_last_retry'] = 0.0
        self._retry_after_transfer()
        st = {
            'available_tokens': int(self.token_to_kv_pool_allocator.available_size()),
            'evictable_tokens': int(self.evictable_size()),
            'protected_tokens': int(self.protected_size()),
            'branches_open': len(self.ac_own.branches),
            'branches_closed': len(self.ac_own.closed),
            'deferred_nodes': len(self.ac_own.deferred),
            'bytes_per_token': self._bytes_per_token(),
            'host_tier': self.ac_host_tier,
            'priority_only': self.ac_priority_only,
            'prioritized_nodes': len(self._ac()['prio']),
            'counters': dict(self.ac_counters),
        }
        if self.cache_controller is not None:
            try:
                st['host_available_tokens'] = int(self.cache_controller.mem_pool_host.available_size())
            except Exception:
                pass
        if check:
            try:
                self.sanity_check()
                st['sanity_check'] = 'ok'
            except Exception as e:  # report, do not crash the server
                st['sanity_check'] = f'failed: {e!r}'
        return st
