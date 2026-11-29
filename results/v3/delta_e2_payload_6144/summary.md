# Observed measurements

Full planned matrix completed: **True**. Planned cells: 3; observed cells: 3.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | B0 | 63852 | 269 | 0 | 529.209 | 531.520 | 0.608 | 0.000 | 0.392 |
| synthetic_branching | B1_branch | 63852 | 269 | 0 | 529.523 | 531.870 | 0.621 | 0.000 | 0.379 |
| synthetic_branching | B2 | 63852 | 269 | 0 | 549.015 | 552.074 | 0.608 | 0.013 | 0.379 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 63852 | 19886 | 5503 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 63852 | 19884 | 5487 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 63852 | 19250 | 12477 | 127682 | N/A | N/A | N/A | 73.218 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 63852 | 0.000 | 0.000 | 529.209 | 529.212 | 0.084 | 536.618 | 536.617 | N/A | N/A | N/A |
| B1_branch | 63852 | -0.013 | 0.013 | 529.523 | 530.010 | 25.510 | 534.044 | 533.789 | N/A | N/A | N/A |
| B2 | 63852 | -0.013 | 0.000 | 549.015 | 549.017 | 0.087 | 539.782 | 539.781 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
