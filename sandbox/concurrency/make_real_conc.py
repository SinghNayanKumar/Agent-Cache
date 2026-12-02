"""Sandbox: one 20-task manifest from the real SWE-bench Lite traces (dev 5 + eval 15), read-only copies.
Each real task is one branch closed at task end, so A0 here = 'free a finished agent's KV first'.
Run inside the container from the repo root: python3 sandbox/concurrency/make_real_conc.py"""
import json, sys
from pathlib import Path
root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from agentcache.traces import read, validate  # noqa: E402
out = root/'sandbox/concurrency/traces/real.json'
if out.exists():
    sys.exit(f'{out} exists; kept')
a, b = read(root/'traces/real_lite_dev.json'), read(root/'traces/real_lite_eval.json')
assert a['meta']['tokenizer_revision'] == b['meta']['tokenizer_revision']
w = {**a, 'meta': {**a['meta'], 'split': 'dev', 'sandbox_splits': 'dev 5 + eval 15', 'sandbox_source': ['traces/real_lite_dev.json', 'traces/real_lite_eval.json']},
     'traces': a['traces'] + b['traces']}
w.pop('sha256', None)
validate(w)
out.write_text(json.dumps(w))
v = validate(read(out))
print(len(w['traces']), 'tasks', {k: v[k] for k in ('max_active_tokens',) if k in v})
