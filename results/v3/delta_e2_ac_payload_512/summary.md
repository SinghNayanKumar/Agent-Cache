# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA A40, 46068 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 7532 | 269 | 0 | 99.290 | 100.697 | 0.842 | 0.000 | 0.158 |
| synthetic_branching | A1 | 7532 | 269 | 0 | 97.803 | 100.717 | 0.842 | 0.000 | 0.158 |
| synthetic_branching | B0 | 7532 | 269 | 0 | 98.249 | 100.937 | 0.838 | 0.000 | 0.162 |
| synthetic_branching | B1_branch | 7532 | 269 | 0 | 98.032 | 100.556 | 0.842 | 0.000 | 0.158 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 7532 | 16945 | 5466 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 7532 | 16947 | 6305 | 5915 | N/A | N/A | N/A | 8.643 | N/A |
| B0 | 7532 | 16945 | 5479 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 7532 | 16945 | 5476 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 7532 | -0.004 | 0.004 | 99.290 | 103.649 | 122.919 | 982.236 | 981.007 | 150722 | 0.192 | 0 |
| A1 | 7532 | -0.004 | 0.004 | 97.803 | 102.602 | 136.073 | 982.340 | 980.979 | 150722 | 0.192 | 150722 |
| B0 | 7532 | 0.000 | 0.000 | 98.249 | 98.252 | 0.079 | 981.063 | 981.063 | N/A | N/A | N/A |
| B1_branch | 7532 | -0.005 | 0.005 | 98.032 | 98.812 | 22.403 | 981.120 | 980.896 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
