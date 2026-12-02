# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 22892 | 220 | 0 | 160.362 | 161.578 | 0.638 | 0.000 | 0.362 |
| synthetic_branching | A1 | 22892 | 220 | 0 | 160.308 | 161.994 | 0.638 | 0.000 | 0.362 |
| synthetic_branching | B0 | 22892 | 220 | 0 | 159.101 | 160.344 | 0.638 | 0.000 | 0.362 |
| synthetic_branching | B1_branch | 22892 | 220 | 0 | 159.755 | 161.214 | 0.638 | 0.000 | 0.362 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 22892 | 18006 | 5446 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 22892 | 18010 | 7956 | 6546 | N/A | N/A | N/A | 26.273 | N/A |
| B0 | 22892 | 18010 | 5499 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 22892 | 18008 | 5458 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 22892 | 0.000 | -0.000 | 160.362 | 165.631 | 125.876 | 375.668 | 374.410 | 458160 | 0.384 | 0 |
| A1 | 22892 | 0.000 | -0.000 | 160.308 | 166.290 | 135.876 | 378.248 | 376.889 | 458160 | 0.384 | 458160 |
| B0 | 22892 | 0.000 | 0.000 | 159.101 | 159.105 | 0.070 | 373.045 | 373.044 | N/A | N/A | N/A |
| B1_branch | 22892 | 0.000 | 0.000 | 159.755 | 160.746 | 27.739 | 374.519 | 374.241 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
