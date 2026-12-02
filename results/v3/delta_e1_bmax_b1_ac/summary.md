# Observed measurements

Full planned matrix completed: **True**. Planned cells: 9; observed cells: 9.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | B1 | 79042 | 799 | 0 | 157.993 | 160.458 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B1 | 158084 | 799 | 0 | 158.288 | 160.506 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B1 | 316167 | 799 | 0 | 159.044 | 160.678 | 0.705 | 0.000 | 0.295 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B1 | 79042 | 21092 | 5519 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1 | 158084 | 25422 | 5527 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1 | 316167 | 34064 | 5522 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B1 | 79042 | N/A | N/A | 157.993 | 158.001 | 0.158 | 1339.450 | 1339.445 | N/A | N/A | N/A |
| B1 | 158084 | N/A | N/A | 158.288 | 158.291 | 0.104 | 1340.607 | 1340.604 | N/A | N/A | N/A |
| B1 | 316167 | N/A | N/A | 159.044 | 159.049 | 0.088 | 1340.799 | 1340.797 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
