"""IPC structs between the HTTP process and the scheduler (defined identically in every process)."""
from typing import Any, Dict

from sglang.srt.managers import io_struct
from sglang.srt.managers.io_struct import BaseReq


class AgentCacheReqInput(BaseReq, kw_only=True):
    op: str
    body: Dict[str, Any]


class AgentCacheReqOutput(BaseReq, kw_only=True):
    success: bool
    body: Dict[str, Any]
    error: str = ""


# The msgpack decoder is built from BaseReq subclasses at io_struct import time.
io_struct.hook_custom_types(AgentCacheReqInput, AgentCacheReqOutput)
