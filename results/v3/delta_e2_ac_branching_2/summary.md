# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA A40, 46068 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 7635 | 94 | 0 | 325.887 | 339.787 | 0.653 | 0.000 | 0.347 |
| synthetic_branching | A1 | 7635 | 94 | 0 | 325.564 | 340.615 | 0.653 | 0.027 | 0.320 |
| synthetic_branching | B0 | 7635 | 94 | 0 | 322.490 | 331.771 | 0.653 | 0.000 | 0.347 |
| synthetic_branching | B1_branch | 7635 | 94 | 0 | 328.236 | 341.098 | 0.653 | 0.000 | 0.347 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 7635 | 17467 | 5463 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 7635 | 17639 | 6298 | 8724 | N/A | N/A | N/A | 8.757 | N/A |
| B0 | 7635 | 16977 | 5471 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 7635 | 17467 | 5476 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 7635 | 0.000 | -0.000 | 325.887 | 330.414 | 42.503 | 361.891 | 361.466 | 152335 | 0.338 | 0 |
| A1 | 7635 | -0.027 | -0.000 | 325.564 | 330.890 | 45.766 | 360.880 | 360.422 | 152194 | 0.338 | 152702 |
| B0 | 7635 | 0.000 | 0.000 | 322.490 | 322.493 | 0.025 | 361.039 | 361.039 | N/A | N/A | N/A |
| B1_branch | 7635 | 0.000 | 0.000 | 328.236 | 328.570 | 7.719 | 361.604 | 361.527 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
