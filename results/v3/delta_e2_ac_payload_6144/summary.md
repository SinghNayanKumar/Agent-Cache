# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA A40, 46068 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 63852 | 269 | 0 | 1078.361 | 1109.790 | 0.621 | 0.000 | 0.379 |
| synthetic_branching | A1 | 63852 | 269 | 0 | 1120.661 | 1138.413 | 0.621 | 0.000 | 0.379 |
| synthetic_branching | B0 | 63852 | 269 | 0 | 1091.760 | 1111.491 | 0.608 | 0.000 | 0.392 |
| synthetic_branching | B1_branch | 63852 | 269 | 0 | 1088.741 | 1114.438 | 0.621 | 0.000 | 0.379 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 63852 | 20141 | 5470 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 63852 | 20155 | 12470 | 39707 | N/A | N/A | N/A | 73.235 | N/A |
| B0 | 63852 | 20143 | 5476 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 63852 | 20143 | 5475 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 63852 | -0.013 | 0.013 | 1078.361 | 1084.816 | 146.021 | 1207.495 | 1206.035 | 1277122 | 0.387 | 0 |
| A1 | 63852 | -0.013 | 0.013 | 1120.661 | 1127.373 | 159.514 | 1216.076 | 1214.481 | 1277122 | 0.387 | 1277122 |
| B0 | 63852 | 0.000 | 0.000 | 1091.760 | 1091.763 | 0.085 | 1213.433 | 1213.432 | N/A | N/A | N/A |
| B1_branch | 63852 | -0.013 | 0.013 | 1088.741 | 1089.921 | 23.655 | 1207.798 | 1207.562 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
