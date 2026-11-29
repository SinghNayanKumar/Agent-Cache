# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 185918 | 1261 | 0 | 180.951 | 183.548 | 0.827 | 0.000 | 0.173 |
| synthetic_branching | A1 | 185918 | 1261 | 0 | 179.398 | 182.435 | 0.827 | 0.000 | 0.173 |
| synthetic_branching | B0 | 185918 | 1261 | 0 | 178.394 | 182.494 | 0.827 | 0.000 | 0.173 |
| synthetic_branching | B1_branch | 185918 | 1261 | 0 | 179.426 | 181.129 | 0.827 | 0.000 | 0.173 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 185918 | 26928 | 5470 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 185918 | 19886 | 25840 | 19628 | N/A | N/A | N/A | 128.072 | N/A |
| B0 | 185918 | 19886 | 5501 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 185918 | 26930 | 5492 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 185918 | 0.000 | -0.000 | 180.951 | 186.828 | 2499.845 | 2185.104 | 2177.605 | 2233406 | 0.184 | 0 |
| A1 | 185918 | 0.000 | -0.000 | 179.398 | 185.918 | 2636.793 | 2191.540 | 2183.630 | 2233406 | 0.184 | 2233406 |
| B0 | 185918 | 0.000 | 0.000 | 178.394 | 178.397 | 2.273 | 2172.833 | 2172.826 | N/A | N/A | N/A |
| B1_branch | 185918 | -0.000 | 0.000 | 179.426 | 179.901 | 408.669 | 2173.844 | 2172.618 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
