# Observed measurements

Full planned matrix completed: **True**. Planned cells: 3; observed cells: 3.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | B0 | 22892 | 314 | 0 | 159.459 | 161.800 | 0.746 | 0.000 | 0.254 |
| synthetic_branching | B1_branch | 22892 | 314 | 0 | 158.589 | 160.360 | 0.752 | 0.000 | 0.248 |
| synthetic_branching | B2 | 22892 | 314 | 0 | 160.059 | 161.923 | 0.746 | 0.006 | 0.248 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 22892 | 19886 | 5458 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 22892 | 19886 | 5483 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 22892 | 19242 | 8011 | 45762 | N/A | N/A | N/A | 26.242 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 22892 | 0.000 | 0.000 | 159.459 | 159.462 | 0.103 | 522.330 | 522.329 | N/A | N/A | N/A |
| B1_branch | 22892 | -0.006 | 0.006 | 158.589 | 158.898 | 26.221 | 522.077 | 521.815 | N/A | N/A | N/A |
| B2 | 22892 | -0.006 | 0.000 | 160.059 | 160.062 | 0.101 | 524.154 | 524.153 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
