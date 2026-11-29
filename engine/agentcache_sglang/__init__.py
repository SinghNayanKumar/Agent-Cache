"""AgentCache engine integration for SGLang 0.5.23 (A0 and A1).

Loaded through SGLang's own plugin framework (entry point group
``sglang.srt.plugins``, see ../agentcache_sglang-0.1.0.dist-info). Putting this
directory on PYTHONPATH is the whole installation; nothing in the SGLang tree
is edited. The plugin is inert unless the server runs with
``--radix-cache-backend agentcache``: the extra endpoints then report
``physical_reclamation: false`` and refuse lifecycle events.

Layout:
  tags.py       request tag carried in the rid (HTTP process -> scheduler)
  logical.py    event validation and handle registry (HTTP process, pure Python)
  ownership.py  branch -> radix-node ownership and reclamation order (pure Python)
  cache.py      AgentCacheRadixCache: UnifiedRadixCache subclass doing the physical work
  scheduler_side.py / http_side.py / plugin.py  wiring into SGLang
"""
import hashlib
from pathlib import Path

_HERE = Path(__file__).resolve().parent


def patch_id() -> str:
    """Content hash of the plugin sources: the 'patch_commit' the harness pins."""
    h = hashlib.sha256()
    files = sorted(_HERE.glob('*.py')) + sorted((_HERE.parent/'agentcache_sglang-0.1.0.dist-info').glob('*'))
    for f in files:
        h.update(f.name.encode()); h.update(b'\0'); h.update(f.read_bytes()); h.update(b'\0')
    return 'sha256:' + h.hexdigest()[:20]
