"""CPU stand-in for `python -m sglang.launch_server`, used only by tests/test_e2e.py.

Implements the endpoints the harness touches with SGLang's field names. The prefix
cache is a longest-common-prefix model; with --enable-hierarchical-cache, hits beyond
the device cap are reported as host hits and counted as load-back transfers.
"""
import argparse, json, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FLAGS = ['--model-path', '--host', '--port', '--dtype', '--context-length', '--max-total-tokens',
         '--max-running-requests', '--stream-interval', '--mem-fraction-static', '--radix-eviction-policy',
         '--disable-radix-cache', '--enable-session-radix-cache', '--enable-hierarchical-cache',
         '--hicache-ratio', '--hicache-write-policy', '--hicache-io-backend', '--enable-metrics']
p = argparse.ArgumentParser(add_help=False)
p.add_argument('--help', action='store_true')
for f in FLAGS:
    if f in ('--disable-radix-cache', '--enable-session-radix-cache', '--enable-hierarchical-cache', '--enable-metrics'):
        p.add_argument(f, action='store_true')
    else:
        p.add_argument(f)
a = p.parse_args()
if a.help:
    print('\n'.join(FLAGS)); sys.exit(0)
cap = int(a.max_total_tokens) if a.max_total_tokens else 400000
state = {'seen': [], 'm': {'sglang:load_back_tokens_total': 0.0, 'sglang:load_back_bytes_total': 0.0,
                           'sglang:load_back_duration_seconds_sum': 0.0, 'sglang:load_back_duration_seconds_count': 0.0,
                           'sglang:hicache_host_used_tokens': 0.0, 'sglang:token_usage': 0.0}}
lock = threading.Lock()
info = {'max_total_num_tokens': cap, 'disable_radix_cache': a.disable_radix_cache,
        'enable_session_radix_cache': a.enable_session_radix_cache,
        'enable_hierarchical_cache': a.enable_hierarchical_cache,
        'hicache_ratio': float(a.hicache_ratio) if a.hicache_ratio else 2.0,
        'hicache_write_policy': a.hicache_write_policy or 'write_through',
        'hicache_io_backend': a.hicache_io_backend or 'kernel'}

class H(BaseHTTPRequestHandler):
    def log_message(self, *x): pass
    def send(self, obj, ctype='application/json'):
        raw = obj.encode() if isinstance(obj, str) else json.dumps(obj).encode()
        self.send_response(200); self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        if self.path == '/health': return self.send({})
        if self.path == '/server_info': return self.send(info)
        if self.path == '/metrics':
            with lock:
                return self.send(''.join(f'{k}{{model_name="m"}} {v}\n' for k, v in state['m'].items()), 'text/plain')
        self.send_response(404); self.end_headers()
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
        if self.path.startswith('/flush_cache'):
            with lock: state['seen'] = []
            return self.send({'success': True})
        if self.path == '/close_session': return self.send({'success': True})
        if self.path != '/generate': return self.send({'success': False})
        ids, n = body['input_ids'], body['sampling_params']['max_new_tokens']
        with lock:
            hit = 0 if a.disable_radix_cache else max([next((i for i, (x, y) in enumerate(zip(s, ids)) if x != y),
                                                            min(len(s), len(ids))) for s in state['seen']] or [0])
            hit = min(hit, len(ids) - 1) if hit else 0
            dev = min(hit, cap // 2) if a.enable_hierarchical_cache else hit
            host = hit - dev
            state['seen'].append(ids)
            if host:
                m = state['m']; m['sglang:load_back_tokens_total'] += host; m['sglang:load_back_bytes_total'] += host * 57344
                m['sglang:load_back_duration_seconds_sum'] += host * 1e-6; m['sglang:load_back_duration_seconds_count'] += 1
                m['sglang:hicache_host_used_tokens'] = float(host)
        meta = {'prompt_tokens': len(ids), 'cached_tokens': hit}
        if hit:  # like SGLang 0.5.23: no details on a full miss
            meta['cached_tokens_details'] = {'device': dev, 'host': host}
        if not body.get('stream'):
            meta.update(completion_tokens=n, output_token_logprobs=[[-0.5, 7, None]] * n,
                        output_top_logprobs=[[[-0.5, 7, None]]] * n)
            return self.send({'text': 'x' * n, 'output_ids': [7] * n, 'meta_info': meta})
        self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.end_headers()
        for k in range(1, n + 1):
            self.wfile.write(('data: ' + json.dumps({'text': 'x' * k, 'output_ids': [7] * k,
                              'meta_info': dict(meta, completion_tokens=k)}) + '\n\n').encode())
        self.wfile.write(b'data: [DONE]\n\n')

ThreadingHTTPServer((a.host, int(a.port)), H).serve_forever()
