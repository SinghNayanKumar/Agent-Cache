"""Write the pgfplots data files of the final report from results/v3.

Usage: python3 results/make_figure_data.py [RESULTS_DIR] [OUT_DIR]
(defaults: results/v3 and report/data). Only reads summary.csv / paired_speedups.csv.
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT/'results/v3'
out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT/'report/data'
out.mkdir(parents=True, exist_ok=True)


def rows(run, name):
    return list(csv.DictReader(open(src/run/name)))


def speedups(run):
    return {(r['policy'], r['budget_tokens']): r for r in rows(run, 'paired_speedups.csv')}


# Fig. 1: E1 (synthetic branching, working-set basis, 3 seeds): R/P and paired speedup vs budget.
POL = ['B0', 'B1_branch', 'B2', 'A0', 'A1']
summ = rows('delta_e1_ac', 'summary.csv')
sp = speedups('delta_e1_ac')
for pol in POL:
    with open(out/f'e1_{pol}.dat', 'w') as f:
        f.write('frac rp speedup lo hi\n')
        for r in sorted((r for r in summ if r['policy'] == pol), key=lambda r: float(r['budget_fraction'])):
            s = sp.get((pol, r['budget_tokens']))
            g, lo, hi = ((1.0, 1.0, 1.0) if s is None else
                         (float(s['geometric_mean_wall_speedup']), float(s['ci95_low']), float(s['ci95_high'])))
            f.write(f"{float(r['budget_fraction'])} {float(r['R_over_P']):.4f} {g:.4f} {g-lo:.4f} {hi-g:.4f}\n")

# Fig. 2: E2 one-factor sweep (50% ws, 1 seed) + paper-default points (25% ws): A0/A1/B1_branch vs B0.
POINTS = [('base', 'delta_e2_ac_base'), ('fan-out 1', 'delta_e2_ac_branching_1'),
          ('fan-out 2', 'delta_e2_ac_branching_2'), ('fan-out 8', 'delta_e2_ac_branching_8'),
          ('depth 1', 'delta_e2_ac_depth_1'), ('depth 3', 'delta_e2_ac_depth_3'),
          ('depth 4 (4x4)', 'delta_e2_paper_ac_depth_4'), ('obs. 512', 'delta_e2_ac_payload_512'),
          ('obs. 6144', 'delta_e2_ac_payload_6144'), ('obs. 8192 (d=1)', 'delta_e2_paper_ac_payload_8192_depth_1'),
          ('revisit 0.0', 'delta_e2_ac_revisit_0.0'), ('revisit 0.5', 'delta_e2_ac_revisit_0.5'),
          ('linear', 'delta_e2_ac_linear_control')]
for pol in ['A0', 'A1', 'B1_branch']:
    with open(out/f'e2_{pol}.dat', 'w') as f:
        f.write('idx label speedup lo hi drp\n')
        for i, (label, run) in enumerate(POINTS):
            s = [r for k, r in speedups(run).items() if k[0] == pol][0]
            summ = rows(run, 'summary.csv')
            rp = {r['policy']: float(r['R_over_P']) for r in summ}
            g = float(s['geometric_mean_wall_speedup'])
            f.write(f"{i} {{{label}}} {g:.4f} {g-float(s['ci95_low']):.4f} "
                    f"{float(s['ci95_high'])-g:.4f} {rp[pol]-rp['B0']:.4f}\n")
print('wrote', sorted(p.name for p in out.glob('*.dat')))
