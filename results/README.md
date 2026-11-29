# Results

- `v3/<run>/summary.csv`, `paired_speedups.csv`, `summary.md`: output of `agentcache summarize` for each complete Delta run (28/11/2026).
- `tables.md`: one table per run (`python3 results/build_tables.py`).
- `make_figure_data.py`: writes `report/data/*.dat` for the report's pgfplots figures.
- `REPORT_DRAFT.md`: the Markdown results write-up that the LaTeX report is based on.

Run names: `delta_<experiment>[_ac]`. `_ac` = paired run on the plugin engine build (Python radix-tree core for every
policy), the only runs where A0/A1 are compared with baselines. The runs without `_ac` are baseline-only runs on the
default (Rust) tree core.

| Run | Experiment | Policies | Budgets | Seeds | GPU |
|---|---|---|---|---|---|
| `delta_e0`, `delta_e0_ac` | E0 output check | NC, B0-B3 / NC, B0, A0, A1 | 25% ws | 1 | A100 / A40 |
| `delta_e1_ac` | E1 memory pressure | B0, B1_branch, B2, A0, A1 | 25/50/100% ws | 3 | A100 |
| `delta_e1` | E1, Table 1 baselines | B0, B1, B1_branch, B2, B3 | 25/50/100% ws | 3 | A100 |
| `delta_e1_bmax_ac`, `_b1_ac`, `_b3_ac` | E1 at the midterm's B_max budgets | all 7 | 25/50/100% B_max | 3 | A100 |
| `delta_e1_linear[_ac]` | E1 append-only control | 5 | tightest feasible, 100% | 3 | A100 / A40 |
| `delta_e2_ac_*`, `delta_e2_*` | E2 one-factor sweep | B0, B1_branch, A0, A1 / B0, B1_branch, B2 | 50% ws | 1 | A40, H200 (base), A100 (revisit) / A100 |
| `delta_e2_paper_ac_*` | E2 4x4 tree, 8,192-token observation | B0, B1_branch, A0, A1 | 25% ws | 1 | A100 |
| `delta_e3_prio`, `delta_e3_sync` | E3 priority-only, synchronous transfers | A0-prio / A1-sync | 25/50% ws | 3 | A100 |
| `delta_e4[_ac]` | E4 perturbed close events | B1_branch, A0, A1 | 25/50% ws | 3 | A100 |
| `delta_real_ac`, `delta_real_dev_ac` | Real SWE-agent traces (15 eval / 5 dev) | 5 | tightest feasible, 100% | 3 / 1 | A40 |

Wall times in `summary.csv` are summed over all traces of a cell (tasks x seeds), not per seed.
