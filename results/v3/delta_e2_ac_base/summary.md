# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA H200, 143771 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 22892 | 269 | 0 | 55.594 | 57.958 | 0.707 | 0.000 | 0.293 |
| synthetic_branching | A1 | 22892 | 269 | 0 | 55.324 | 57.580 | 0.707 | 0.000 | 0.293 |
| synthetic_branching | B0 | 22892 | 269 | 0 | 54.668 | 57.056 | 0.697 | 0.000 | 0.303 |
| synthetic_branching | B1_branch | 22892 | 269 | 0 | 55.169 | 57.456 | 0.707 | 0.000 | 0.293 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 22892 | 18258 | 5381 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 22892 | 18282 | 7861 | 15131 | N/A | N/A | N/A | 26.259 | N/A |
| B0 | 22892 | 18258 | 5350 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 22892 | 18258 | 5350 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 22892 | -0.010 | 0.010 | 55.594 | 60.631 | 141.589 | 170.796 | 169.380 | 457922 | 0.311 | 0 |
| A1 | 22892 | -0.010 | 0.010 | 55.324 | 60.517 | 142.332 | 172.980 | 171.556 | 457922 | 0.311 | 457922 |
| B0 | 22892 | 0.000 | 0.000 | 54.668 | 54.670 | 0.077 | 169.286 | 169.285 | N/A | N/A | N/A |
| B1_branch | 22892 | -0.010 | 0.010 | 55.169 | 55.884 | 26.704 | 169.501 | 169.234 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
