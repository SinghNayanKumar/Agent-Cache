# Observed measurements

Full planned matrix completed: **True**. Planned cells: 45; observed cells: 45.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 79042 | 799 | 0 | 159.974 | 162.225 | 0.704 | 0.000 | 0.296 |
| synthetic_branching | A0 | 158084 | 799 | 0 | 159.016 | 162.164 | 0.704 | 0.000 | 0.296 |
| synthetic_branching | A0 | 316167 | 799 | 0 | 160.006 | 161.589 | 0.704 | 0.000 | 0.296 |
| synthetic_branching | A1 | 79042 | 799 | 0 | 159.921 | 162.392 | 0.704 | 0.000 | 0.296 |
| synthetic_branching | A1 | 158084 | 799 | 0 | 159.676 | 162.619 | 0.704 | 0.000 | 0.296 |
| synthetic_branching | A1 | 316167 | 799 | 0 | 160.234 | 161.940 | 0.704 | 0.000 | 0.296 |
| synthetic_branching | B0 | 79042 | 799 | 0 | 158.716 | 160.758 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B0 | 158084 | 799 | 0 | 159.605 | 161.066 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B0 | 316167 | 799 | 0 | 158.629 | 161.028 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B1_branch | 79042 | 799 | 0 | 158.306 | 161.465 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B1_branch | 158084 | 799 | 0 | 159.904 | 161.266 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B1_branch | 316167 | 799 | 0 | 159.535 | 160.952 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B2 | 79042 | 799 | 0 | 159.171 | 161.129 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B2 | 158084 | 799 | 0 | 159.340 | 161.483 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B2 | 316167 | 799 | 0 | 158.617 | 163.347 | 0.705 | 0.000 | 0.295 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 79042 | 19886 | 5512 | N/A | N/A | N/A | N/A | N/A | N/A |
| A0 | 158084 | 19882 | 5509 | N/A | N/A | N/A | N/A | N/A | N/A |
| A0 | 316167 | 19250 | 5512 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 79042 | 19886 | 14162 | 15131 | N/A | N/A | N/A | 78.783 | N/A |
| A1 | 158084 | 19886 | 22809 | 15131 | N/A | N/A | N/A | 78.783 | N/A |
| A1 | 316167 | 19886 | 40097 | 15131 | N/A | N/A | N/A | 78.783 | N/A |
| B0 | 79042 | 19252 | 5516 | N/A | N/A | N/A | N/A | N/A | N/A |
| B0 | 158084 | 19886 | 5517 | N/A | N/A | N/A | N/A | N/A | N/A |
| B0 | 316167 | 19886 | 5516 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 79042 | 18654 | 5515 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 158084 | 19886 | 5510 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 316167 | 19886 | 5520 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 79042 | 19882 | 14155 | 45762 | N/A | N/A | N/A | 78.725 | N/A |
| B2 | 158084 | 18650 | 22801 | 45762 | N/A | N/A | N/A | 78.725 | N/A |
| B2 | 316167 | 19242 | 40093 | 45762 | N/A | N/A | N/A | 78.725 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 79042 | 0.000 | -0.000 | 159.974 | 164.722 | 131.121 | 1343.575 | 1339.641 | 1373860 | 0.314 | 0 |
| A0 | 158084 | 0.000 | -0.000 | 159.016 | 164.075 | 130.598 | 1344.186 | 1340.268 | 1373860 | 0.314 | 0 |
| A0 | 316167 | 0.000 | -0.000 | 160.006 | 164.784 | 132.315 | 1345.021 | 1341.052 | 1373860 | 0.314 | 0 |
| A1 | 79042 | 0.000 | -0.000 | 159.921 | 165.292 | 138.038 | 1350.906 | 1346.765 | 1373860 | 0.314 | 1373860 |
| A1 | 158084 | 0.000 | -0.000 | 159.676 | 165.036 | 140.321 | 1351.215 | 1347.005 | 1373860 | 0.314 | 1373860 |
| A1 | 316167 | 0.000 | -0.000 | 160.234 | 165.216 | 143.506 | 1352.096 | 1347.791 | 1373860 | 0.314 | 1373860 |
| B0 | 79042 | 0.000 | 0.000 | 158.716 | 158.720 | 0.088 | 1339.457 | 1339.455 | N/A | N/A | N/A |
| B0 | 158084 | 0.000 | 0.000 | 159.605 | 159.608 | 0.088 | 1340.509 | 1340.506 | N/A | N/A | N/A |
| B0 | 316167 | 0.000 | 0.000 | 158.629 | 158.632 | 0.089 | 1340.178 | 1340.175 | N/A | N/A | N/A |
| B1_branch | 79042 | 0.000 | 0.000 | 158.306 | 159.004 | 25.494 | 1339.945 | 1339.180 | N/A | N/A | N/A |
| B1_branch | 158084 | 0.000 | 0.000 | 159.904 | 160.473 | 24.981 | 1341.293 | 1340.544 | N/A | N/A | N/A |
| B1_branch | 316167 | 0.000 | 0.000 | 159.535 | 160.115 | 24.367 | 1341.049 | 1340.318 | N/A | N/A | N/A |
| B2 | 79042 | 0.000 | 0.000 | 159.171 | 159.174 | 0.091 | 1346.071 | 1346.069 | N/A | N/A | N/A |
| B2 | 158084 | 0.000 | 0.000 | 159.340 | 159.343 | 0.089 | 1346.690 | 1346.687 | N/A | N/A | N/A |
| B2 | 316167 | 0.000 | 0.000 | 158.617 | 158.620 | 0.087 | 1347.083 | 1347.081 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
