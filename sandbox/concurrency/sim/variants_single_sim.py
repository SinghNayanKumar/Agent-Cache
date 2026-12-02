"""Single agent (N=1), cache reset per task as on Delta, budget = fraction of each variant's largest
per-task working set (E1/E2 protocol). Usage: python3 sandbox/concurrency/sim/variants_single_sim.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from variants_sim import VARIANTS, make          # noqa: E402
from concurrency_sim import simulate, Cache      # noqa: E402

def ws(t):   # distinct tokens a task inserts (input + output), infinite cache
    c = Cache(10**12); rank = lambda n: n.last
    from concurrency_sim import output_ids
    for e in t['events']:
        if e['op'] == 'request':
            c.insert(e['input_ids'] + output_ids(e['input_ids'], e['max_new_tokens']), rank)
    return c.size

for name, spec in VARIANTS.items():
    tasks = make(*spec)[:10]
    W = max(ws(t) for t in tasks)
    P = [sum(len(e['input_ids']) for e in t['events'] if e['op'] == 'request') for t in tasks]
    out = []
    for f in (0.25, 0.5):
        row = []
        for pol in ('B0', 'A0'):
            try:
                r = sum(simulate([t], round(f * W), 1, pol)[0] * p for t, p in zip(tasks, P)) / sum(P)
                row.append(f'{pol} {r:.3f}')
            except RuntimeError:
                row.append(f'{pol} infeasible')
        out.append(f'{f:.2f} ws: ' + ' '.join(row))
    print(f'{name:30s} ws={W:6d}  ' + '   '.join(out), flush=True)
