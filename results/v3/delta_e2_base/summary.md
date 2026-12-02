# Observed measurements

Full planned matrix completed: **True**. Planned cells: 3; observed cells: 3.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | B0 | 22892 | 269 | 0 | 160.602 | 162.145 | 0.697 | 0.000 | 0.303 |
| synthetic_branching | B1_branch | 22892 | 269 | 0 | 160.482 | 162.281 | 0.707 | 0.000 | 0.293 |
| synthetic_branching | B2 | 22892 | 269 | 0 | 159.990 | 162.356 | 0.697 | 0.010 | 0.293 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 22892 | 18654 | 5496 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 22892 | 19242 | 5488 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 22892 | 18012 | 8014 | 45762 | N/A | N/A | N/A | 26.242 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 22892 | 0.000 | 0.000 | 160.602 | 160.606 | 0.088 | 451.645 | 451.644 | N/A | N/A | N/A |
| B1_branch | 22892 | -0.010 | 0.010 | 160.482 | 161.040 | 25.333 | 451.142 | 450.889 | N/A | N/A | N/A |
| B2 | 22892 | -0.010 | 0.000 | 159.990 | 159.996 | 0.097 | 452.987 | 452.986 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
