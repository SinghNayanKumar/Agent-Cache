"""Branch tag carried from the HTTP process to the scheduler inside the request id.

`rid` is an existing GenerateReqInput field that already travels through the
tokenizer manager, the IPC structs and the scheduler's Req, so no request
schema needs extending. The tag is self-delimiting and collision-free
(base64 of the JSON pair plus a random suffix that keeps rids unique).
"""
import base64
import json
import uuid

PREFIX = 'ac1.'


def encode(session_id: str, branch_id: str) -> str:
    raw = json.dumps([session_id, branch_id], separators=(',', ':')).encode()
    return PREFIX + base64.urlsafe_b64encode(raw).decode().rstrip('=') + '.' + uuid.uuid4().hex


def parse(rid):
    """(session_id, branch_id) for a tagged rid, else None."""
    if not isinstance(rid, str):
        return None
    i = rid.find(PREFIX)
    if i < 0:
        return None
    parts = rid[i + len(PREFIX):].split('.')
    if len(parts) < 2:
        return None
    b = parts[0]
    try:
        sid, bid = json.loads(base64.urlsafe_b64decode(b + '=' * (-len(b) % 4)))
    except Exception:
        return None
    if not isinstance(sid, str) or not isinstance(bid, str):
        return None
    return sid, bid
