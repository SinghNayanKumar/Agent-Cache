"""Confirmatory analysis (CONFIRMATORY.md): read-only over runs/conc_f*. Writes results_confirmatory.md.
Primary: makespan ratio policy/B0 per (family, budget, N), paired by seed; mean of seeds, 95% t-interval.
Also R/P, switch TTFT p50, req/s. Capped cells are flagged and excluded from makespan ratios."""
import json, math, re, statistics as st
from collections import defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776}
cells = defaultdict(dict)   # (family, budget, N) -> seed -> policy -> summary
gpus = defaultdict(set)
for run in sorted(HERE.glob('runs/conc_f*')):
    m = re.match(r'conc_(fE1e4h200|fE1e4|fE1h200|fE1|frev|fwl|freal)(\d*)_f([a-z0-9]+?)(\d{3})?$', run.name)
    if not m: continue
    fam, tseed, mode, oseed = m.groups()
    seed = tseed or oseed or '100'
    for d in run.glob('[0-9]*'):
        s = json.loads((d / 'status.json').read_text()) if (d / 'status.json').exists() else {}
        if s.get('status') != 'ok': continue
        key = (fam, s['budget'], s['concurrency'])
        cells[key].setdefault(seed, {})[s['policy']] = s['summary']
        gpus[fam].add(s.get('gpu', '?').split(',')[0])
def ci(xs):
    if len(xs) < 2: return f'{xs[0]:.3f} (1 seed)' if xs else '-'
    mu, sd = st.mean(xs), st.stdev(xs); h = T95[len(xs) - 1] * sd / math.sqrt(len(xs))
    return f'{mu:.3f} [{mu-h:.3f}, {mu+h:.3f}]'
out = ['# Confirmatory results (makespan ratio vs B0; < 1 = faster). 95% t-interval over seeds.', '',
       'GPU per family: ' + '; '.join(f'{k}: {", ".join(sorted(v))}' for k, v in sorted(gpus.items())), '',
       '| family | budget | N | seeds | R/P B0 | R/P A0 | R/P B1_branch | makespan A0/B0 | makespan B1_branch/B0 | sw TTFT p50 B0/A0/B1b ms | capped |',
       '|---|---:|---:|---:|---:|---:|---:|---|---|---|---|']
for key in sorted(cells, key=lambda k: (k[0], -k[1], k[2])):
    seeds = {s: p for s, p in cells[key].items() if all(x in p for x in ('B0', 'A0', 'B1_branch'))}
    if not seeds: continue
    capped = any(p[x].get('capped') for p in seeds.values() for x in p)
    rp = {x: st.mean(p[x]['R_over_P'] for p in seeds.values()) for x in ('B0', 'A0', 'B1_branch')}
    r = {x: [p[x]['makespan_s'] / p['B0']['makespan_s'] for p in seeds.values()] for x in ('A0', 'B1_branch')}
    sw = '/'.join(f"{st.mean(p[x].get('switch_ttft_p50_ms') or p[x].get('ttft_p50_ms') or 0 for p in seeds.values()):.0f}" for x in ('B0', 'A0', 'B1_branch'))
    out.append(f'| {key[0]} | {key[1]} | {key[2]} | {len(seeds)} | {rp["B0"]:.3f} | {rp["A0"]:.3f} | {rp["B1_branch"]:.3f} | '
               + ('excluded' if capped else ci(r['A0'])) + ' | ' + ('excluded' if capped else ci(r['B1_branch'])) + f' | {sw} | {"yes" if capped else ""} |')
(HERE / 'results_confirmatory.md').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
