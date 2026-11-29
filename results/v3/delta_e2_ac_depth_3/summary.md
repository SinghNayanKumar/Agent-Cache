# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA A40, 46068 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 92668 | 1065 | 0 | 346.890 | 360.340 | 0.782 | 0.000 | 0.218 |
| synthetic_branching | A1 | 92668 | 1065 | 0 | 350.206 | 359.935 | 0.782 | 0.000 | 0.218 |
| synthetic_branching | B0 | 92668 | 1065 | 0 | 352.803 | 363.916 | 0.781 | 0.000 | 0.219 |
| synthetic_branching | B1_branch | 92668 | 1065 | 0 | 354.379 | 364.120 | 0.782 | 0.000 | 0.218 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 92668 | 21633 | 5479 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 92668 | 21653 | 15608 | 17442 | N/A | N/A | N/A | 106.347 | N/A |
| B0 | 92668 | 21631 | 5480 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 92668 | 21631 | 5482 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 92668 | -0.001 | 0.001 | 346.890 | 352.740 | 577.728 | 4160.459 | 4154.682 | 1854548 | 0.231 | 0 |
| A1 | 92668 | -0.001 | 0.001 | 350.206 | 355.860 | 607.244 | 4171.217 | 4165.145 | 1854548 | 0.231 | 1854548 |
| B0 | 92668 | 0.000 | 0.000 | 352.803 | 352.807 | 0.354 | 4160.948 | 4160.944 | N/A | N/A | N/A |
| B1_branch | 92668 | -0.001 | 0.001 | 354.379 | 354.906 | 91.769 | 4161.673 | 4160.755 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
