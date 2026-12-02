# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA A40, 46068 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 79554 | 897 | 0 | 333.841 | 340.010 | 0.714 | 0.000 | 0.286 |
| synthetic_branching | A1 | 79554 | 897 | 0 | 334.882 | 344.512 | 0.714 | 0.000 | 0.286 |
| synthetic_branching | B0 | 79554 | 897 | 0 | 335.271 | 343.043 | 0.711 | 0.000 | 0.289 |
| synthetic_branching | B1_branch | 79554 | 897 | 0 | 330.802 | 337.804 | 0.715 | 0.000 | 0.285 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 79554 | 20901 | 5466 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 79554 | 20917 | 14184 | 21792 | N/A | N/A | N/A | 91.254 | N/A |
| B0 | 79554 | 20901 | 5476 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 79554 | 20901 | 5471 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 79554 | -0.003 | 0.003 | 333.841 | 338.742 | 457.977 | 3476.205 | 3471.625 | 1591352 | 0.303 | 0 |
| A1 | 79554 | -0.003 | 0.003 | 334.882 | 340.633 | 482.840 | 3486.977 | 3482.148 | 1591352 | 0.303 | 1591352 |
| B0 | 79554 | 0.000 | 0.000 | 335.271 | 335.275 | 0.302 | 3476.835 | 3476.832 | N/A | N/A | N/A |
| B1_branch | 79554 | -0.004 | 0.004 | 330.802 | 331.598 | 79.463 | 3471.136 | 3470.342 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
