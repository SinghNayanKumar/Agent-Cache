"""Trace variants x concurrency in the CPU cache simulator (R/P only, no timing).

Variants are tree workloads chosen so that abandoning should help: many dead branches,
late revisits of suspended branches, long observations. Each runs with N agents sharing
one KV pool (full A100 B_max and 25% of it). Toy byte tokenizer; prompt sizes in tokens match
the GPU traces (calibration in out_concurrency.txt).
Usage: python3 sandbox/concurrency/sim/variants_sim.py > sandbox/concurrency/sim/out_variants.txt
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from agentcache.traces import tree_trace, _toy_encode, _filler   # noqa: E402
from concurrency_sim import simulate                               # noqa: E402

VARIANTS = {   # name: branching, depth, payload, revisit
    'base b4 d2 p2048 r0.25': (4, 2, 2048, 0.25),
    'revisit b4 d2 p2048 r0.75': (4, 2, 2048, 0.75),
    'wide b8 d2 p2048 r0.5': (8, 2, 2048, 0.5),
    'deep b3 d3 p2048 r0.5': (3, 3, 2048, 0.5),
    'long obs b4 d2 p6144 r0.5': (4, 2, 6144, 0.5),
    'wide+long b6 d2 p4096 r0.75': (6, 2, 4096, 0.75),
}
TASKS, SEED = 32, 300


def make(b, d, p, r):
    fill = _filler(_toy_encode)
    out = []
    for i in range(TASKS):
        rng = random.Random(f'{SEED}-{i}')
        prefix = _toy_encode(f'Task {SEED}-{i}. ') + fill('Inspect the repository and repair the failing test. ', 2048)
        out.append(tree_trace(f't{i}', prefix, _toy_encode, fill, b, d, p, 128, r, rng))
    return out


def main():
    for name, spec in VARIANTS.items():
        tasks = make(*spec)
        print(f'== {name} ({TASKS} tasks)', flush=True)
        for cap, label in ((316167, 'B_max'), (79042, '25% B_max')):
            for conc in (1, 4, 8, 16, 32):
                row = []
                for pol in ('B0', 'PRIO', 'A0'):
                    try:
                        rp, _ = simulate(tasks, cap, conc, pol)
                        row.append(f'{pol} {rp:.3f}')
                    except RuntimeError:
                        row.append(f'{pol} infeasible')
                print(f'  {label:9s} N={conc:2d}: ' + '  '.join(row), flush=True)


if __name__ == '__main__':
    main()
