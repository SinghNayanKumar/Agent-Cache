"""E0 verdict from one aws_final_e0 run: every policy vs NC on tokens and sampled-token logprobs.

The logprob tolerance is upstream's own caching envelope: B0 (stock radix cache) vs NC.
A policy passes if its tokens match NC and its max |logprob| error is within
max(B0-vs-NC error, --floor). Usage: python3 aws/check_e0.py runs/<e0 run> [--floor 1e-3]
"""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentcache.analysis import compare

p = argparse.ArgumentParser(); p.add_argument('run'); p.add_argument('--floor', type=float, default=1e-3)
a = p.parse_args()
run = Path(a.run); out = run.parent.parent/'analysis'/(run.name+'_e0'); out.mkdir(parents=True, exist_ok=True)
policies = json.loads((run/'config.json').read_text())['policies']
ns = lambda pol, atol: argparse.Namespace(reference=str(run), candidate=str(run), policy=pol, reference_policy='NC',
                                         match='event', logprob_atol=atol, out=str(out/f'{pol}_vs_NC.json'))
envelope = compare(ns('B0', None))['max_abs_logprob_diff'] or 0.0
atol = max(envelope, a.floor)
verdict = {'envelope_B0_vs_NC': envelope, 'atol': atol, 'policies': {}}
for pol in policies:
    if pol == 'NC':
        continue
    try:
        r = compare(ns(pol, atol)); verdict['policies'][pol] = {'passed': r['passed'], 'max_abs_logprob_diff': r['max_abs_logprob_diff']}
    except Exception as exc:
        verdict['policies'][pol] = {'passed': False, 'error': str(exc)}
(out/'verdict.json').write_text(json.dumps(verdict, indent=2))
print(json.dumps(verdict, indent=2))
sys.exit(0 if all(v['passed'] for v in verdict['policies'].values()) else 1)
