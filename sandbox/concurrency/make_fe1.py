"""fE1 = the paper's exact E1 workload for the concurrent test: traces/final_tree.json (seed 100) +
traces/seeds/final_tree_s101.json + final_tree_s102.json = 30 distinct tasks (10 per seed), unchanged.
Reads the paper traces read-only; writes only sandbox/concurrency/traces/fE1.json (validated first, in a temp file)."""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
src = [ROOT / 'traces/final_tree.json', ROOT / 'traces/seeds/final_tree_s101.json', ROOT / 'traces/seeds/final_tree_s102.json']
out = ROOT / 'sandbox/concurrency/traces/fE1.json'
if out.exists():
    sys.exit(f'{out} exists; kept')
ws = [json.loads(p.read_text()) for p in src]
meta = dict(ws[0]['meta'])
meta['params'] = {**meta['params'], 'tasks': sum(len(w['traces']) for w in ws), 'seed': [w['meta']['seed'] for w in ws]}
meta['notes'] = meta.get('notes', '') + ' Sandbox concurrency: paper E1 seeds 100/101/102 concatenated, tasks unchanged.'
meta['sandbox_sources'] = [str(p.relative_to(ROOT)) for p in src]
traces = [t for w in ws for t in w['traces']]
assert len({t['task_id'] for t in traces}) == len(traces) == 30
tmp = out.with_suffix('.tmp.json')
tmp.write_text(json.dumps({**{k: v for k, v in ws[0].items() if k not in ('meta', 'traces')}, 'meta': meta, 'traces': traces}))
subprocess.run([sys.executable, '-m', 'agentcache', 'validate', '--traces', str(tmp)], check=True, cwd=ROOT, stdout=subprocess.DEVNULL)
tmp.rename(out)
print(out, len(traces), 'tasks')
