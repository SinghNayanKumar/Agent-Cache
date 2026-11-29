# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA A40, 46068 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_linear | A0 | 4273 | 50 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | A1 | 4273 | 50 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | B0 | 4273 | 50 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | B1_branch | 4273 | 50 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 4273 | 16777 | 5468 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 4273 | 16777 | 5943 | 4764 | N/A | N/A | N/A | 2.732 | N/A |
| B0 | 4273 | 16777 | 5481 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 4273 | 16777 | 5477 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 4273 | 0.000 | 0.000 | N/A | N/A | 4.410 | 184.597 | 184.553 | 42640 | 0.275 | 0 |
| A1 | 4273 | 0.000 | 0.000 | N/A | N/A | 5.037 | 184.830 | 184.780 | 42640 | 0.275 | 47640 |
| B0 | 4273 | 0.000 | 0.000 | N/A | N/A | 0.003 | 184.587 | 184.587 | N/A | N/A | N/A |
| B1_branch | 4273 | 0.000 | 0.000 | N/A | N/A | 1.110 | 184.590 | 184.579 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
