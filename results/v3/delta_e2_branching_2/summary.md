# Observed measurements

Full planned matrix completed: **True**. Planned cells: 3; observed cells: 3.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | B0 | 7635 | 94 | 0 | 160.016 | 161.730 | 0.653 | 0.000 | 0.347 |
| synthetic_branching | B1_branch | 7635 | 94 | 0 | 159.726 | 161.263 | 0.653 | 0.000 | 0.347 |
| synthetic_branching | B2 | 7635 | 94 | 0 | 159.961 | 161.610 | 0.653 | 0.027 | 0.319 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 7635 | 17390 | 5504 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 7635 | 19240 | 5482 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 7635 | 17390 | 6334 | 15262 | N/A | N/A | N/A | 8.752 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 7635 | 0.000 | 0.000 | 160.016 | 160.019 | 0.030 | 157.302 | 157.302 | N/A | N/A | N/A |
| B1_branch | 7635 | 0.000 | 0.000 | 159.726 | 160.104 | 8.202 | 157.409 | 157.327 | N/A | N/A | N/A |
| B2 | 7635 | -0.027 | 0.000 | 159.961 | 159.964 | 0.029 | 157.319 | 157.319 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
