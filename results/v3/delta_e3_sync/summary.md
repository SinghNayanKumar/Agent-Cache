# Observed measurements

Full planned matrix completed: **True**. Planned cells: 6; observed cells: 6.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A1 | 11446 | 799 | 0 | 158.998 | 161.490 | 0.700 | 0.004 | 0.296 |
| synthetic_branching | A1 | 22892 | 799 | 0 | 159.394 | 161.592 | 0.704 | 0.000 | 0.296 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A1 | 11446 | 19242 | 6763 | 15258 | N/A | N/A | N/A | 78.783 | N/A |
| A1 | 22892 | 19886 | 8026 | 15131 | N/A | N/A | N/A | 78.783 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A1 | 11446 | N/A | N/A | 158.998 | 164.231 | 140.066 | 1350.692 | 1346.490 | 1372971 | 0.314 | 1373860 |
| A1 | 22892 | N/A | N/A | 159.394 | 164.568 | 144.063 | 1349.924 | 1345.602 | 1373860 | 0.314 | 1373860 |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
