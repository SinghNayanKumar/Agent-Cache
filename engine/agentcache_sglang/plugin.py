"""SGLang plugin entry point (group sglang.srt.plugins, name agentcache).

load() runs in every SGLang process (launch_server main, scheduler,
detokenizer) before servers are built; it must be idempotent and cheap.
"""
import logging
import multiprocessing
import os
import sys

log = logging.getLogger('agentcache')
_DONE = False


FLAGS = {'--agentcache-sync-transfers': 'AGENTCACHE_SYNC_TRANSFERS',
         '--agentcache-priority-only': 'AGENTCACHE_PRIORITY_ONLY'}


def _strip_flags():
    # Our own flags: SGLang's argparse would reject them, so consume them here (main process).
    for flag, env in FLAGS.items():
        if flag in sys.argv:
            sys.argv = [a for a in sys.argv if a != flag]
            os.environ[env] = '1'   # inherited by the scheduler process


def _register_backend():
    from sglang.srt.mem_cache import registry

    def factory(ctx):
        from .cache import AgentCacheRadixCache
        return registry.create_unified_radix_cache(ctx, cache_class=AgentCacheRadixCache)
    try:
        registry.register_radix_cache_backend('agentcache', factory)
    except ValueError:
        pass   # already registered in this process


def _wrap_scheduler():
    from sglang.srt.managers.scheduler import Scheduler
    from sglang.utils import TypeBasedDispatcher
    from .messages import AgentCacheReqInput
    from . import scheduler_side
    if getattr(Scheduler, '_agentcache_wrapped', False):
        return
    orig = Scheduler.init_request_dispatcher

    def init_request_dispatcher(self):
        orig(self)
        self._request_dispatcher += TypeBasedDispatcher(
            [(AgentCacheReqInput, lambda recv: scheduler_side.handle(self, recv))])

    Scheduler.init_request_dispatcher = init_request_dispatcher
    Scheduler._agentcache_wrapped = True


def load():
    global _DONE
    if _DONE:
        return
    _DONE = True
    from . import messages  # noqa: F401  (registers the IPC structs in this process)
    _register_backend()
    main = multiprocessing.parent_process() is None
    if main:
        _strip_flags()
    if main or 'sglang.srt.managers.scheduler' in sys.modules:
        _wrap_scheduler()
    if main:
        from . import http_side
        http_side.install_tokenizer_side()
        http_side.install_http_side()
    log.info('agentcache plugin loaded (main=%s, pid=%s)', main, os.getpid())
