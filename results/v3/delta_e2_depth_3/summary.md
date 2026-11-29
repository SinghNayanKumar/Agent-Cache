# Observed measurements

Full planned matrix completed: **True**. Planned cells: 3; observed cells: 3.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | B0 | 92668 | 1065 | 0 | 168.479 | 169.812 | 0.781 | 0.000 | 0.219 |
| synthetic_branching | B1_branch | 92668 | 1065 | 0 | 168.658 | 170.110 | 0.782 | 0.000 | 0.218 |
| synthetic_branching | B2 | 92668 | 1065 | 0 | 169.195 | 172.393 | 0.781 | 0.001 | 0.218 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 92668 | 18654 | 5486 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 92668 | 19886 | 5487 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 92668 | 18654 | 15640 | 185250 | N/A | N/A | N/A | 106.230 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 92668 | 0.000 | 0.000 | 168.479 | 168.483 | 0.361 | 1809.922 | 1809.919 | N/A | N/A | N/A |
| B1_branch | 92668 | -0.001 | 0.001 | 168.658 | 169.250 | 101.260 | 1810.991 | 1809.978 | N/A | N/A | N/A |
| B2 | 92668 | -0.001 | 0.000 | 169.195 | 169.199 | 0.410 | 1820.221 | 1820.217 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
