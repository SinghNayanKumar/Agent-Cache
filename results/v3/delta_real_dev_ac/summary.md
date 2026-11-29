# Observed measurements

Full planned matrix completed: **True**. Planned cells: 5; observed cells: 5.
GPU per cell: NVIDIA A40, 46068 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| real | A0 | 16253 | 108 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |
| real | A1 | 16253 | 108 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |
| real | B0 | 16253 | 108 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |
| real | B1_branch | 16253 | 108 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |
| real | B2 | 16253 | 108 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 16253 | 17473 | 5466 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 16253 | 17475 | 7267 | 17952 | N/A | N/A | N/A | 4.523 | N/A |
| B0 | 16253 | 17473 | 5471 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 16253 | 17473 | 5478 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 16253 | 17475 | 7265 | 17912 | N/A | N/A | N/A | 4.523 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 16253 | 0.000 | 0.000 | N/A | N/A | 5.857 | 253.559 | 253.530 | 74736 | 0.097 | 0 |
| A1 | 16253 | 0.000 | 0.000 | N/A | N/A | 13.393 | 254.000 | 253.933 | 74736 | 0.097 | 78883 |
| B0 | 16253 | 0.000 | 0.000 | N/A | N/A | 0.004 | 253.292 | 253.292 | N/A | N/A | N/A |
| B1_branch | 16253 | 0.000 | 0.000 | N/A | N/A | 1.175 | 253.626 | 253.621 | N/A | N/A | N/A |
| B2 | 16253 | 0.000 | 0.000 | N/A | N/A | 0.003 | 253.702 | 253.702 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
