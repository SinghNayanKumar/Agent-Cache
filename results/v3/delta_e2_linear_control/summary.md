# Observed measurements

Full planned matrix completed: **True**. Planned cells: 3; observed cells: 3.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_linear | B0 | 4273 | 50 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | B1_branch | 4273 | 50 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |
| synthetic_linear | B2 | 4273 | 50 | 0 | N/A | N/A | 0.733 | 0.000 | 0.267 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 4273 | 17390 | 5507 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 4273 | 17390 | 5467 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 4273 | 17390 | 5977 | 4764 | N/A | N/A | N/A | 2.732 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 4273 | 0.000 | 0.000 | N/A | N/A | 0.004 | 79.907 | 79.907 | N/A | N/A | N/A |
| B1_branch | 4273 | 0.000 | 0.000 | N/A | N/A | 1.324 | 79.950 | 79.937 | N/A | N/A | N/A |
| B2 | 4273 | 0.000 | 0.000 | N/A | N/A | 0.004 | 80.000 | 80.000 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
