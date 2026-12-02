# Observed measurements

Full planned matrix completed: **True**. Planned cells: 6; observed cells: 6.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | B0 | 11446 | 269 | 0 | N/A | N/A | 0.678 | 0.000 | 0.322 |
| synthetic_branching | B1 | 11446 | 269 | 0 | N/A | N/A | 0.678 | 0.000 | 0.322 |
| synthetic_branching | B1_branch | 11446 | 269 | 0 | N/A | N/A | 0.703 | 0.000 | 0.297 |
| synthetic_branching | B2 | 11446 | 269 | 0 | N/A | N/A | 0.678 | 0.020 | 0.303 |
| synthetic_branching | B3 | 11446 | 269 | 0 | N/A | N/A | 0.675 | 0.022 | 0.303 |
| synthetic_branching | NC | 11446 | 269 | 0 | N/A | N/A | 0.000 | 0.000 | 1.000 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 11446 | 17390 | 5537 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1 | 11446 | 17390 | 5537 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 11446 | 17390 | 5526 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 11446 | 17392 | 6790 | 21796 | N/A | N/A | N/A | 27.203 | N/A |
| B3 | 11446 | 17392 | 6788 | 21796 | N/A | N/A | N/A | 27.203 | N/A |
| NC | 11446 | 17414 | 5578 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 11446 | 0.000 | 0.000 | N/A | N/A | 0.073 | 458.958 | 458.957 | N/A | N/A | N/A |
| B1 | 11446 | 0.000 | 0.000 | N/A | N/A | 0.078 | 459.270 | 459.270 | N/A | N/A | N/A |
| B1_branch | 11446 | -0.025 | 0.025 | N/A | N/A | 20.955 | 456.916 | 456.706 | N/A | N/A | N/A |
| B2 | 11446 | -0.020 | 0.000 | N/A | N/A | 0.075 | 459.650 | 459.650 | N/A | N/A | N/A |
| B3 | 11446 | -0.020 | -0.003 | N/A | N/A | 0.089 | 459.555 | 459.554 | N/A | N/A | N/A |
| NC | 11446 | 0.678 | -0.678 | N/A | N/A | 0.083 | 520.291 | 520.290 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
