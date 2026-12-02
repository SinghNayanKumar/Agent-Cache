"""pgfplots data for the report's concurrency figure, from results_confirmatory.md (no run data needed).
Usage: python3 sandbox/concurrency/make_figure_data_conc.py   -> report/data/conc_<family>_<policy>.dat
Columns: n ratio lo hi (makespan ratio policy/B0 at B_max, mean of 3 seeds; lo/hi = distance to the 95% t-interval)."""
import re
from pathlib import Path
HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / 'report' / 'data'
rows = [[c.strip() for c in l.strip('|\n').split('|')] for l in open(HERE / 'results_confirmatory.md') if l.startswith('| f')]
def parse(cell):
    m = re.match(r'([\d.]+) \[([\d.]+), ([\d.]+)\]', cell)
    return tuple(map(float, m.groups())) if m else None
for fam in ('fE1', 'frev', 'fwl'):
    for pol, col in (('A0', 7), ('B1_branch', 8)):
        with open(OUT / f'conc_{fam}_{pol}.dat', 'w') as f:
            f.write('n ratio lo hi\n')
            for r in rows:
                v = parse(r[col])
                if r[0] == fam and r[1] == '316167' and v:
                    f.write(f'{r[2]} {v[0]:.3f} {v[0]-v[1]:.3f} {v[2]-v[0]:.3f}\n')
