# Confirmatory experiment: concurrent agents sharing one GPU (written 2026-11-29, before any cell ran)

Follow-up to the paper's Future-work hypothesis ("the policy could matter with many concurrent agents on one GPU").
The pilot (runs/conc_*, single_*) chose the grid; nothing below is tuned after seeing confirmatory data.
v2 (11:10 CST, still before any confirmatory cell started): added fE1 (the paper's exact E1 tasks) as the
primary workload and order seeds 100-102 as in the paper; more lanes.
v3 (13:00 CST, still before any confirmatory cell started): Delta queues (batch partitions start Dec 9+)
force one GPU type per workload family, as the paper did (one GPU type per run, real traces on A40):
**fE1 + revisit on A100-SXM4-40GB** (paper E1 GPU), **real traces on A40** (the paper's real-trace GPU),
**widelong on H200** (declared deviation; its cells would exceed the cap on A40). All seeds of a family
run on the same GPU type, so seed-averaged ratios never mix hardware. Fallback (fallback_wl.sh): if the H200
has not started widelong by 22:00 CST, the whole widelong family moves to the A100 lanes. If the H200 would
idle, it replicates fE1 (separate run names) as a hardware-robustness check.

## What stays identical to the paper
Same pinned SGLang container, Qwen2.5-Coder-7B-Instruct BF16, context 16,384, greedy, 128 output tokens,
same plugin build, same policies' code, B_max = 316,167 tokens (midterm literal budgets 100% and 25% B_max),
same R/P accounting, same real traces (20 SWE-agent / SWE-bench Lite trajectories),
seeds 100/101/102. configs/conc_f*.json are copies of the paper-derived conc_bmax.json; only budgets,
concurrency, cell cap and seed differ. **Only change: concurrency N > 1** (N agent threads share one server,
`--max-running-requests N`; cache reset once per cell instead of per task).

## Hypotheses
- **H1 (primary).** Under KV pressure from N concurrent agents (below saturation), freeing abandoned branches
  (A0, B1_branch) lowers makespan of a fixed task set vs LRU (B0). At N=1 the paper found no time gain.
- **H2.** Same cells: lower R/P and lower switch TTFT than B0.
- **H3 (null controls).** No pressure (revisit at B_max N<=16; real traces, which never branch): no gain;
  A0 may be a few % slower (event overhead, as in the paper).
- **H4 (declared negative).** Past saturation (widelong, B_max, N=32) all policies thrash and A0 can be worse
  than B0; reported as a limitation (motivates lifecycle-aware admission control, already in Future work).

## Workloads
- **fE1 (primary):** the paper's E1 tree (prefix 2048, depth 2, fan-out 4, obs 2048, revisit 0.25), tasks
  unchanged: final_tree.json + seeds/final_tree_s101/s102 = 30 tasks (make_fe1.py).
- **frev300/301/302:** E1 tree with revisit 0.75 (one E2-style factor changed), 32 tasks per trace seed.
- **fwl300/301/302:** stress tree (fan-out 6, obs 4096, revisit 0.75), 32 tasks per trace seed.
- **freal:** the paper's real traces (real_lite dev 5 + eval 15).

| mode | trace | budget | N | cap s | order seeds |
|---|---|---:|---|---:|---|
| fe1b | fE1 | B_max | 8, 16, 32 | 2000 | 100, 101, 102 |
| fe1q | fE1 | 25% B_max | 4, 8, 12 | 2000 | 100, 101, 102 |
| fbrev | frev300/301/302 | B_max | 8, 16, 32 | 2000 | 100 |
| fqrev | frev300/301/302 | 25% B_max | 4, 8 | 2000 | 100 |
| fbwl | fwl300/301/302 | B_max | 4, 8, 16 | 2000 | 100 |
| fsat | fwl300/301/302 | B_max | 32 | 1080 | 100 |
| fbreal | freal | B_max | 8, 16 | 2000 | 100, 101, 102 |
| fqreal | freal | 25% B_max | 4, 8, 16 | 2000 | 100, 101, 102 |

Policies B0, B1_branch, A0 in every cell (the paper's main comparison; B1/B2/B3/A1 not rerun: B1 = LRU and
the host tier was overhead in the paper). Seed = cell order and task order within a cell. 180 cells.
Cap 2000 s is a safety stop: non-saturated cells should finish every task (pilot max ~1730 s). A capped
non-fsat cell is reported and excluded from makespan tests.

## Analysis (fixed now)
- Primary: makespan ratio policy/B0 per (workload, budget, N), paired by seed; mean of the 3 seeds with a
  95% t-interval and each seed's value. H1 holds for a group if the interval is < 1.
- Paper-compatible: per-task speedup = B0 task wall / policy task wall, geometric mean, 95% bootstrap over
  tasks (10k), R/P, switch TTFT p50/p95, req/s, evicted tokens.
- fsat: tasks finished within 1080 s and R/P; no makespan claim.
- All numbers from summarize.py / an analysis script over runs/conc_f*; no hand-picked cells.

## v4 addendum (30/11 00:45 CST): E4 under concurrency — ADDED AFTER seeing fE1/real/revisit results
Declared as post-hoc in motivation, but fixed before any E4 cell runs. Reason: the paper's only claimed edge of
A0 over B1_branch is robustness to missing/late close events (E4: B1_branch 0.325 > LRU 0.318 at N=1); the
concurrent results so far favour B1_branch, so the paper's line needs this check.
- **H5.** With the paper's E4 traces (half the closes withheld to task end, a quarter of the rest delayed 8 events),
  B1_branch loses its concurrent advantage (pinned sessions) and A0's makespan ratio is <= B1_branch's.
- Workload fE1e4 = traces/final_tree_e4.json + seeds/final_tree_e4_s101/s102 (30 tasks, make_fe4.py), A100 only.
- Grid = the fE1 pressure points: B_max N=32 (fe4b), 25% B_max N=8, 12 (fe4q); order seeds 100-102; 27 cells.
- Same analysis as fE1 (analyze_conf.py). An H200 replica runs only if the H200 would otherwise idle.
