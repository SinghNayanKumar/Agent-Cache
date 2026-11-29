# Observed measurements

Full planned matrix completed: **True**. Planned cells: 3; observed cells: 3.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | B0 | 7532 | 269 | 0 | 49.497 | 50.640 | 0.838 | 0.000 | 0.162 |
| synthetic_branching | B1_branch | 7532 | 269 | 0 | 49.486 | 50.764 | 0.842 | 0.000 | 0.158 |
| synthetic_branching | B2 | 7532 | 269 | 0 | 49.249 | 50.379 | 0.838 | 0.005 | 0.158 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 7532 | 19882 | 5499 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 7532 | 19886 | 5487 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 7532 | 19250 | 6323 | 15042 | N/A | N/A | N/A | 8.626 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 7532 | 0.000 | 0.000 | 49.497 | 49.512 | 0.218 | 424.966 | 424.964 | N/A | N/A | N/A |
| B1_branch | 7532 | -0.005 | 0.005 | 49.486 | 50.374 | 26.601 | 425.079 | 424.813 | N/A | N/A | N/A |
| B2 | 7532 | -0.005 | 0.000 | 49.249 | 49.257 | 0.192 | 424.939 | 424.937 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
