"""Select real SWE-agent trajectories (nebius/SWE-agent-trajectories parquet) for convert-messages.

Deterministic: resolved runs only (target=True), one per SWE-bench instance, ordered by
sha256(instance_id/model_name), first N. Roles: system (system_prompt) / user / ai -> assistant.
Usage (inside the container): python3 -I aws/extract_swe_agent.py PARQUET OUT.jsonl [--n 20]
"""
import argparse
import hashlib
import json

import pyarrow.parquet as pq

ap = argparse.ArgumentParser()
ap.add_argument('parquet'); ap.add_argument('out'); ap.add_argument('--n', type=int, default=20)
a = ap.parse_args()
rows = pq.read_table(a.parquet, columns=['instance_id', 'model_name', 'target', 'trajectory', 'exit_status']).to_pylist()
key = lambda r: hashlib.sha256(f"{r['instance_id']}/{r['model_name']}".encode()).hexdigest()
picked, seen = [], set()
for r in sorted((r for r in rows if r['target']), key=key):
    if r['instance_id'] in seen:
        continue
    msgs = []
    for m in r['trajectory']:
        role = {'ai': 'assistant'}.get(m['role'], m['role'])
        text = m['system_prompt'] if role == 'system' else m['text']
        if text:
            msgs.append({'role': role, 'content': text})
    if sum(m['role'] == 'assistant' for m in msgs) < 2:
        continue
    seen.add(r['instance_id'])
    picked.append({'task_id': f"swe-{r['instance_id']}", 'messages': msgs,
                   'source': {'dataset': 'nebius/SWE-agent-trajectories', 'file': 'data/train-00000-of-00012.parquet',
                              'instance_id': r['instance_id'], 'model_name': r['model_name'],
                              'exit_status': r['exit_status'], 'resolved': True}})
    if len(picked) == a.n:
        break
with open(a.out, 'w') as f:
    for p in picked:
        f.write(json.dumps(p) + '\n')
print(json.dumps({'candidates_resolved': sum(r['target'] for r in rows), 'picked': len(picked),
                  'turns': [sum(m['role'] == 'assistant' for m in p['messages']) for p in picked]}))
