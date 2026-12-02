# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 22892 | 314 | 0 | 158.684 | 159.879 | 0.752 | 0.000 | 0.248 |
| synthetic_branching | A1 | 22892 | 314 | 0 | 159.561 | 161.409 | 0.752 | 0.000 | 0.248 |
| synthetic_branching | B0 | 22892 | 314 | 0 | 158.934 | 160.870 | 0.746 | 0.000 | 0.254 |
| synthetic_branching | B1_branch | 22892 | 314 | 0 | 157.806 | 159.335 | 0.752 | 0.000 | 0.248 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 22892 | 18006 | 5460 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 22892 | 18010 | 7971 | 17436 | N/A | N/A | N/A | 26.253 | N/A |
| B0 | 22892 | 18006 | 5471 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 22892 | 18006 | 5473 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 22892 | -0.006 | 0.006 | 158.684 | 162.922 | 144.285 | 525.282 | 523.839 | 457822 | 0.263 | 0 |
| A1 | 22892 | -0.006 | 0.006 | 159.561 | 164.101 | 160.853 | 527.398 | 525.790 | 457822 | 0.263 | 457822 |
| B0 | 22892 | 0.000 | 0.000 | 158.934 | 158.937 | 0.097 | 523.617 | 523.616 | N/A | N/A | N/A |
| B1_branch | 22892 | -0.006 | 0.006 | 157.806 | 157.951 | 25.239 | 523.632 | 523.380 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
