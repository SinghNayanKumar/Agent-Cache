# Observed measurements

Full planned matrix completed: **True**. Planned cells: 3; observed cells: 3.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | B0 | 79554 | 897 | 0 | 158.339 | 159.848 | 0.711 | 0.000 | 0.289 |
| synthetic_branching | B1_branch | 79554 | 897 | 0 | 158.302 | 159.773 | 0.715 | 0.000 | 0.285 |
| synthetic_branching | B2 | 79554 | 897 | 0 | 158.213 | 160.012 | 0.711 | 0.004 | 0.285 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 79554 | 19882 | 5501 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 79554 | 18654 | 5486 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 79554 | 19882 | 14216 | 159034 | N/A | N/A | N/A | 91.196 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 79554 | 0.000 | 0.000 | 158.339 | 158.342 | 0.316 | 1510.082 | 1510.078 | N/A | N/A | N/A |
| B1_branch | 79554 | -0.004 | 0.004 | 158.302 | 159.100 | 89.253 | 1509.640 | 1508.747 | N/A | N/A | N/A |
| B2 | 79554 | -0.004 | 0.000 | 158.213 | 158.216 | 0.335 | 1518.786 | 1518.783 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
