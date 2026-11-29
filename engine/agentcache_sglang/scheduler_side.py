"""Scheduler-process handler. Control messages are processed between batches,
so tree operations here never race a forward pass."""
import logging
import os
import traceback

from .messages import AgentCacheReqOutput

log = logging.getLogger('agentcache')


def _cache(sched):
    from .cache import AgentCacheRadixCache
    tc = getattr(sched, 'tree_cache', None)
    return tc if isinstance(tc, AgentCacheRadixCache) else None


def _idle(sched):
    try:
        return bool(sched.is_fully_idle())
    except Exception:
        return False


def handle(sched, recv):
    try:
        body = _dispatch(sched, recv.op, recv.body or {})
        return AgentCacheReqOutput(success=True, body=body)
    except Exception as e:  # never kill the scheduler for a bad control message
        log.error('agentcache %s failed: %s', recv.op, traceback.format_exc())
        return AgentCacheReqOutput(success=False, body={}, error=f'{type(e).__name__}: {e}')


def _dispatch(sched, op, body):
    tc = _cache(sched)
    if op == 'capabilities':
        return {'physical_reclamation': tc is not None,
                'host_tier': bool(tc is not None and tc.ac_host_tier),
                'sync_transfers': os.environ.get('AGENTCACHE_SYNC_TRANSFERS') == '1',
                'priority_only': os.environ.get('AGENTCACHE_PRIORITY_ONLY') == '1',
                'page_size': int(getattr(getattr(sched, 'tree_cache', None), 'page_size', 1) or 1)}
    if tc is None:
        raise RuntimeError('server not started with --radix-cache-backend agentcache')
    if op == 'event':
        return tc.ac_event(body)
    if op == 'reset':
        if not _idle(sched):
            raise RuntimeError('reset refused: requests still running')
        tc.ac_own.reset()
        tc.ac_counters.clear()
        return {'reset': True}
    if op == 'stats':
        return tc.ac_stats(check=bool(body.get('check')) and _idle(sched))
    raise ValueError(f'unknown op {op!r}')
