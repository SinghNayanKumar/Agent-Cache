# Observed measurements

Full planned matrix completed: **True**. Planned cells: 30; observed cells: 30.
GPU per cell: NVIDIA A40, 46068 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_linear | A0 | 4273 | 150 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | A0 | 4777 | 150 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | A1 | 4273 | 150 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | A1 | 4777 | 150 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | B0 | 4273 | 150 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | B0 | 4777 | 150 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | B1_branch | 4273 | 150 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | B1_branch | 4777 | 150 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | B2 | 4273 | 150 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | B2 | 4777 | 150 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 4273 | 16777 | 5483 | N/A | N/A | N/A | N/A | N/A | N/A |
| A0 | 4777 | 16777 | 5484 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 4273 | 16777 | 5946 | 4764 | N/A | N/A | N/A | 8.196 | N/A |
| A1 | 4777 | 16777 | 5999 | 4764 | N/A | N/A | N/A | 8.196 | N/A |
| B0 | 4273 | 16777 | 5483 | N/A | N/A | N/A | N/A | N/A | N/A |
| B0 | 4777 | 16777 | 5486 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 4273 | 16777 | 5482 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 4777 | 16777 | 5479 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 4273 | 16777 | 5946 | 4764 | N/A | N/A | N/A | 8.196 | N/A |
| B2 | 4777 | 16777 | 6011 | 4764 | N/A | N/A | N/A | 8.196 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 4273 | 0.000 | 0.000 | N/A | N/A | 4.027 | 553.760 | 553.639 | 127920 | 0.275 | 0 |
| A0 | 4777 | 0.000 | 0.000 | N/A | N/A | 4.437 | 553.836 | 553.703 | 142920 | 0.308 | 0 |
| A1 | 4273 | 0.000 | 0.000 | N/A | N/A | 4.918 | 554.259 | 554.111 | 127920 | 0.275 | 142920 |
| A1 | 4777 | 0.000 | 0.000 | N/A | N/A | 5.229 | 554.590 | 554.433 | 142920 | 0.308 | 142920 |
| B0 | 4273 | 0.000 | 0.000 | N/A | N/A | 0.003 | 553.718 | 553.717 | N/A | N/A | N/A |
| B0 | 4777 | 0.000 | 0.000 | N/A | N/A | 0.003 | 553.811 | 553.811 | N/A | N/A | N/A |
| B1_branch | 4273 | 0.000 | 0.000 | N/A | N/A | 1.059 | 553.961 | 553.929 | N/A | N/A | N/A |
| B1_branch | 4777 | 0.000 | 0.000 | N/A | N/A | 1.099 | 553.470 | 553.437 | N/A | N/A | N/A |
| B2 | 4273 | 0.000 | 0.000 | N/A | N/A | 0.004 | 554.001 | 554.001 | N/A | N/A | N/A |
| B2 | 4777 | 0.000 | 0.000 | N/A | N/A | 0.004 | 554.200 | 554.200 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
