# Observed measurements

Full planned matrix completed: **True**. Planned cells: 30; observed cells: 30.
GPU per cell: NVIDIA A40, 46068 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| real | A0 | 16240 | 987 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |
| real | A0 | 18472 | 987 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |
| real | A1 | 16240 | 987 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |
| real | A1 | 18472 | 987 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |
| real | B0 | 16240 | 987 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |
| real | B0 | 18472 | 987 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |
| real | B1_branch | 16240 | 987 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |
| real | B1_branch | 18472 | 987 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |
| real | B2 | 16240 | 987 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |
| real | B2 | 18472 | 987 | 0 | N/A | N/A | 0.909 | 0.000 | 0.091 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 16240 | 17467 | 5478 | N/A | N/A | N/A | N/A | N/A | N/A |
| A0 | 18472 | 17635 | 5483 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 16240 | 17469 | 7259 | 18423 | N/A | N/A | N/A | 42.093 | N/A |
| A1 | 18472 | 17639 | 7504 | 18125 | N/A | N/A | N/A | 42.093 | N/A |
| B0 | 16240 | 17467 | 5479 | N/A | N/A | N/A | N/A | N/A | N/A |
| B0 | 18472 | 17635 | 5481 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 16240 | 17467 | 5482 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 18472 | 17635 | 5483 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 16240 | 17469 | 7252 | 18125 | N/A | N/A | N/A | 42.029 | N/A |
| B2 | 18472 | 17639 | 7502 | 18125 | N/A | N/A | N/A | 42.040 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 16240 | 0.000 | 0.000 | N/A | N/A | 6.500 | 2351.608 | 2351.315 | 704004 | 0.097 | 0 |
| A0 | 18472 | 0.000 | 0.000 | N/A | N/A | 7.804 | 2353.127 | 2352.776 | 734046 | 0.102 | 0 |
| A1 | 16240 | 0.000 | 0.000 | N/A | N/A | 11.102 | 2353.952 | 2353.452 | 704004 | 0.097 | 734046 |
| A1 | 18472 | 0.000 | 0.000 | N/A | N/A | 11.111 | 2354.512 | 2354.012 | 734046 | 0.102 | 734046 |
| B0 | 16240 | 0.000 | 0.000 | N/A | N/A | 0.003 | 2350.889 | 2350.889 | N/A | N/A | N/A |
| B0 | 18472 | 0.000 | 0.000 | N/A | N/A | 0.003 | 2352.389 | 2352.389 | N/A | N/A | N/A |
| B1_branch | 16240 | 0.000 | 0.000 | N/A | N/A | 1.112 | 2349.618 | 2349.568 | N/A | N/A | N/A |
| B1_branch | 18472 | 0.000 | 0.000 | N/A | N/A | 1.362 | 2351.298 | 2351.236 | N/A | N/A | N/A |
| B2 | 16240 | 0.000 | 0.000 | N/A | N/A | 0.003 | 2352.699 | 2352.699 | N/A | N/A | N/A |
| B2 | 18472 | 0.000 | 0.000 | N/A | N/A | 0.003 | 2353.985 | 2353.985 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
