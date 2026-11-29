"""Select 20 real SWE-agent trajectories on SWE-bench Lite for convert-messages (paper §4.1).

Source: the public SWE-bench experiments submission evaluation/lite/20240620_sweagent_claude3.5sonnet
(SWE-agent + Claude 3.5 Sonnet), trajectories from s3://swe-bench-submissions/lite/<run>/trajs/ and
the resolved list from results/results.json of github.com/swe-bench/experiments.
Deterministic: resolved instances that have a trajectory, ordered by sha256(instance_id), first N
with >= 2 assistant turns. The first --dev of them are the debugging/tuning split, the rest the
evaluation split (paper: 5 + 15). Only the primary agent's history is kept (roles as recorded).
Per trajectory the record keeps the paper's audit fields: prompts/responses (messages), tool calls
with output sizes, task id, agent and model, source URL and the trajectory file's sha256.
Usage: python3 -I aws/extract_swe_lite.py TRAJ_DIR RESULTS_JSON OUT_PREFIX [--n 20 --dev 5]
-> OUT_PREFIX_dev.jsonl, OUT_PREFIX_eval.jsonl
"""
import argparse
import hashlib
import json
from pathlib import Path

RUN = '20240620_sweagent_claude3.5sonnet'
URL = f'https://swe-bench-submissions.s3.amazonaws.com/lite/{RUN}/trajs/'

ap = argparse.ArgumentParser()
ap.add_argument('trajs'); ap.add_argument('results'); ap.add_argument('out_prefix')
ap.add_argument('--n', type=int, default=20); ap.add_argument('--dev', type=int, default=5)
a = ap.parse_args()
resolved = set(json.loads(Path(a.results).read_text())['resolved'])
files = {p.stem: p for p in Path(a.trajs).glob('*.traj')}
order = sorted((i for i in resolved if i in files), key=lambda i: hashlib.sha256(i.encode()).hexdigest())


def text(c):
    if isinstance(c, str):
        return c
    if isinstance(c, list):  # content blocks
        return ''.join(b.get('text', '') if isinstance(b, dict) else str(b) for b in c)
    return '' if c is None else str(c)


picked = []
for iid in order:
    raw = files[iid].read_bytes()
    d = json.loads(raw)
    msgs = [{'role': m['role'], 'content': text(m.get('content'))}
            for m in d.get('history', []) if m.get('agent', 'primary') == 'primary'
            and m.get('role') in ('system', 'user', 'assistant') and text(m.get('content'))]
    if sum(m['role'] == 'assistant' for m in msgs) < 2:
        continue
    steps = d.get('trajectory', [])
    picked.append({'task_id': f'swe-{iid}', 'messages': msgs, 'source': {
        'dataset': 'SWE-bench Lite', 'submission': RUN, 'agent': 'SWE-agent',
        'model': 'claude-3-5-sonnet', 'instance_id': iid, 'resolved': True,
        'exit_status': d.get('info', {}).get('exit_status'),
        'source_url': URL + files[iid].name, 'traj_sha256': hashlib.sha256(raw).hexdigest(),
        'tool_calls': [{'action': (s.get('action') or '')[:200], 'observation_chars': len(s.get('observation') or '')}
                       for s in steps]}})
    if len(picked) == a.n:
        break
if len(picked) < a.n:
    raise SystemExit(f'only {len(picked)} usable trajectories')
for name, part in (('dev', picked[:a.dev]), ('eval', picked[a.dev:])):
    with open(f'{a.out_prefix}_{name}.jsonl', 'w') as f:
        for p in part:
            f.write(json.dumps(p) + '\n')
print(json.dumps({'resolved_with_traj': len(order), 'picked': len(picked),
                  'dev': [p['task_id'] for p in picked[:a.dev]],
                  'turns': [sum(m['role'] == 'assistant' for m in p['messages']) for p in picked]}))
