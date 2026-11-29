"""HTTP-process side: /agentcache/* routes and the /generate tagging middleware."""
import asyncio
import json
import logging

from . import patch_id, tags
from .logical import LogicalRegistry
from .messages import AgentCacheReqInput

log = logging.getLogger('agentcache')

REGISTRY = LogicalRegistry()
_EVENT_LOCK = None


def _lock():
    global _EVENT_LOCK
    if _EVENT_LOCK is None:
        _EVENT_LOCK = asyncio.Lock()
    return _EVENT_LOCK


def install_tokenizer_side():
    """Add the 'agentcache' FanOutCommunicator (built in TokenizerManager.init_communicators)."""
    from sglang.srt.managers import tokenizer_control_mixin as m
    from .messages import AgentCacheReqOutput
    if not any(s[0] == 'agentcache' for s in m._COMMUNICATOR_SPECS):
        m._COMMUNICATOR_SPECS.append(('agentcache', AgentCacheReqOutput))

    async def agentcache_call(self, op, body):
        self.auto_create_handle_loop()
        results = await self.agentcache_communicator(AgentCacheReqInput(op=op, body=body))
        r = results[0]
        if not r.success:
            raise RuntimeError(r.error or 'agentcache scheduler call failed')
        return r.body

    m.TokenizerControlMixin.agentcache_call = agentcache_call


def _tm():
    from sglang.srt.entrypoints import http_server
    return http_server.get_global_state().tokenizer_manager


async def _call(op, body=None):
    return await _tm().agentcache_call(op, body or {})


def _json(status, content):
    from fastapi.responses import ORJSONResponse
    return ORJSONResponse(status_code=status, content=content)


async def capabilities():
    sched = await _call('capabilities')
    return {'schema': 1, 'physical_reclamation': bool(sched['physical_reclamation']),
            'exact_context': True, 'host_tier': bool(sched['host_tier']),
            'sync_transfers': bool(sched['sync_transfers']), 'priority_only': bool(sched.get('priority_only')),
            'page_size': sched.get('page_size', 1),
            'patch_commit': patch_id()}


async def event(request):
    try:
        ev = await request.json()
    except Exception:
        return _json(400, {'success': False, 'error': 'invalid JSON'})
    async with _lock():
        status, info = REGISTRY.check_event(ev)
        if status == 'duplicate':
            return dict(info, duplicate=True)
        if status == 'error':
            return _json(400, {'success': False, 'error': info,
                               'ack_event_id': ev.get('id') if isinstance(ev, dict) else None})
        body = ev
        if ev['op'] == 'abandon' and ev.get('cascade'):
            body = dict(ev, also_close=REGISTRY.descendants(ev['session_id'], ev['branch']))
        try:
            resp = await _call('event', body)
        except Exception as e:
            return _json(409, {'success': False, 'error': str(e), 'ack_event_id': ev.get('id')})
        resp['repeat_close'] = REGISTRY.is_repeat_close(ev)
        REGISTRY.commit_event(ev, resp, also_close=body.get('also_close') or ())
        return resp


async def reset():
    async with _lock():
        try:
            await _call('reset')
        except Exception as e:
            return _json(409, {'success': False, 'error': str(e)})
        REGISTRY.reset()
        return {'success': True}


async def stats(request):
    check = request.query_params.get('check') in ('1', 'true')
    body = await _call('stats', {'check': check})
    body['logical_sessions'] = len(REGISTRY.sessions)
    return body


class TagMiddleware:
    """Pops the `agentcache` field from /generate bodies (FastAPI's strict
    contract check would reject it), validates it, and tags the request id."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (scope.get('type') != 'http' or scope.get('path') != '/generate'
                or scope.get('method') not in ('POST', 'PUT')):
            return await self.app(scope, receive, send)
        chunks, more = [], True
        while more:
            msg = await receive()
            if msg['type'] != 'http.request':
                return await self.app(scope, _replay([msg], receive), send)
            chunks.append(msg.get('body', b''))
            more = msg.get('more_body', False)
        body = b''.join(chunks)
        if b'"agentcache"' in body:
            try:
                obj = json.loads(body)
            except Exception:
                obj = None
            if isinstance(obj, dict) and 'agentcache' in obj:
                tag = obj.pop('agentcache')
                err = (REGISTRY.tag_request(tag.get('session_id'), tag.get('branch_id'), obj.get('input_ids'))
                       if isinstance(tag, dict) else 'agentcache tag must be an object')
                if err is not None:
                    return await _send_json(send, 400, {'error': {'message': err, 'type': 'agentcache'}})
                obj['rid'] = tags.encode(tag['session_id'], tag['branch_id'])
                body = json.dumps(obj).encode()
                hdrs = [(k, v) for k, v in scope.get('headers', []) if k.lower() != b'content-length']
                scope = dict(scope, headers=hdrs + [(b'content-length', str(len(body)).encode())])
        msg = {'type': 'http.request', 'body': body, 'more_body': False}
        return await self.app(scope, _replay([msg], receive), send)


def _replay(msgs, receive):
    msgs = list(msgs)

    async def r():
        if msgs:
            return msgs.pop(0)
        return await receive()
    return r


async def _send_json(send, status, content):
    data = json.dumps(content).encode()
    await send({'type': 'http.response.start', 'status': status,
                'headers': [(b'content-type', b'application/json'), (b'content-length', str(len(data)).encode())]})
    await send({'type': 'http.response.body', 'body': data})


def install_http_side():
    from fastapi import Request
    from sglang.srt.entrypoints import http_server
    app = http_server.app
    if getattr(app.state, 'agentcache_installed', False):
        return
    app.state.agentcache_installed = True

    async def _caps():
        return await capabilities()

    async def _event(request: Request):
        return await event(request)

    async def _reset():
        return await reset()

    async def _stats(request: Request):
        return await stats(request)

    app.add_api_route('/agentcache/capabilities', _caps, methods=['GET', 'POST'])
    app.add_api_route('/agentcache/event', _event, methods=['POST'])
    app.add_api_route('/agentcache/reset', _reset, methods=['POST'])
    app.add_api_route('/agentcache/stats', _stats, methods=['GET', 'POST'])
    app.add_middleware(TagMiddleware)
