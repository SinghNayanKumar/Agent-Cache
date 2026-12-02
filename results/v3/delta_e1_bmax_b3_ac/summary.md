# Observed measurements

Full planned matrix completed: **True**. Planned cells: 9; observed cells: 9.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | B3 | 79042 | 799 | 0 | 158.670 | 160.675 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B3 | 158084 | 799 | 0 | 159.652 | 160.975 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B3 | 316167 | 799 | 0 | 159.653 | 162.072 | 0.705 | 0.000 | 0.295 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B3 | 79042 | 21106 | 14162 | 45762 | N/A | N/A | N/A | 78.725 | N/A |
| B3 | 158084 | 25456 | 22812 | 45762 | N/A | N/A | N/A | 78.725 | N/A |
| B3 | 316167 | 34132 | 40104 | 45762 | N/A | N/A | N/A | 78.725 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B3 | 79042 | N/A | N/A | 158.670 | 158.674 | 0.082 | 1345.665 | 1345.662 | N/A | N/A | N/A |
| B3 | 158084 | N/A | N/A | 159.652 | 159.657 | 0.087 | 1348.074 | 1348.071 | N/A | N/A | N/A |
| B3 | 316167 | N/A | N/A | 159.653 | 159.656 | 0.089 | 1349.195 | 1349.192 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
