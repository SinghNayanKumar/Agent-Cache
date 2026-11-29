# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA A40, 46068 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 5452 | 69 | 0 | 313.610 | 324.818 | 0.517 | 0.000 | 0.483 |
| synthetic_branching | A1 | 5452 | 69 | 0 | 314.621 | 325.579 | 0.517 | 0.059 | 0.423 |
| synthetic_branching | B0 | 5452 | 69 | 0 | 314.934 | 324.491 | 0.518 | 0.000 | 0.482 |
| synthetic_branching | B1_branch | 5452 | 69 | 0 | 315.511 | 326.485 | 0.518 | 0.000 | 0.482 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 5452 | 16865 | 5459 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 5452 | 16865 | 6072 | 8720 | N/A | N/A | N/A | 6.251 | N/A |
| B0 | 5452 | 16865 | 5486 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 5452 | 16865 | 5480 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 5452 | 0.000 | -0.000 | 313.610 | 318.196 | 30.952 | 264.282 | 263.973 | 109036 | 0.450 | 0 |
| A1 | 5452 | -0.059 | -0.000 | 314.621 | 319.563 | 32.716 | 263.015 | 262.687 | 109014 | 0.449 | 109014 |
| B0 | 5452 | 0.000 | 0.000 | 314.934 | 314.936 | 0.018 | 263.965 | 263.965 | N/A | N/A | N/A |
| B1_branch | 5452 | 0.000 | 0.000 | 315.511 | 316.038 | 5.226 | 264.129 | 264.077 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
