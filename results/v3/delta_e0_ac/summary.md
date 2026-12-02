# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA A40, 46068 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 11446 | 269 | 0 | N/A | N/A | 0.703 | 0.000 | 0.297 |
| synthetic_branching | A1 | 11446 | 269 | 0 | N/A | N/A | 0.703 | 0.004 | 0.293 |
| synthetic_branching | B0 | 11446 | 269 | 0 | N/A | N/A | 0.678 | 0.000 | 0.322 |
| synthetic_branching | NC | 11446 | 269 | 0 | N/A | N/A | 0.000 | 0.000 | 1.000 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 11446 | 17201 | 5565 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 11446 | 17203 | 6791 | 15131 | N/A | N/A | N/A | 26.259 | N/A |
| B0 | 11446 | 17201 | 5541 | N/A | N/A | N/A | N/A | N/A | N/A |
| NC | 11446 | 17225 | 5540 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 11446 | -0.025 | 0.025 | N/A | N/A | 126.345 | 1045.060 | 1043.797 | 457928 | 0.311 | 0 |
| A1 | 11446 | -0.029 | 0.025 | N/A | N/A | 133.781 | 1047.117 | 1045.779 | 457668 | 0.311 | 457922 |
| B0 | 11446 | 0.000 | 0.000 | N/A | N/A | 0.081 | 1049.207 | 1049.206 | N/A | N/A | N/A |
| NC | 11446 | 0.678 | -0.678 | N/A | N/A | 0.078 | 1185.436 | 1185.435 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
