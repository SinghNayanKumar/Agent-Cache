# Observed measurements

Full planned matrix completed: **True**. Planned cells: 3; observed cells: 3.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | B0 | 6301 | 46 | 0 | 149.963 | 161.407 | 0.643 | 0.000 | 0.357 |
| synthetic_branching | B1_branch | 6301 | 46 | 0 | 150.400 | 162.101 | 0.643 | 0.000 | 0.357 |
| synthetic_branching | B2 | 6301 | 46 | 0 | 150.328 | 161.444 | 0.643 | 0.000 | 0.357 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 6301 | 17392 | 5494 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 6301 | 17392 | 5483 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 6301 | 18008 | 6176 | 6546 | N/A | N/A | N/A | 3.754 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 6301 | 0.000 | 0.000 | 149.963 | 149.966 | 0.015 | 75.659 | 75.659 | N/A | N/A | N/A |
| B1_branch | 6301 | 0.000 | 0.000 | 150.400 | 150.403 | 3.538 | 75.681 | 75.646 | N/A | N/A | N/A |
| B2 | 6301 | 0.000 | 0.000 | 150.328 | 150.331 | 0.015 | 75.975 | 75.974 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
