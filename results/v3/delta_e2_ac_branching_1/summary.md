# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA A40, 46068 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 6301 | 46 | 0 | 308.890 | 332.283 | 0.643 | 0.000 | 0.357 |
| synthetic_branching | A1 | 6301 | 46 | 0 | 310.453 | 332.597 | 0.643 | 0.000 | 0.357 |
| synthetic_branching | B0 | 6301 | 46 | 0 | 310.910 | 333.471 | 0.643 | 0.000 | 0.357 |
| synthetic_branching | B1_branch | 6301 | 46 | 0 | 310.767 | 330.812 | 0.643 | 0.000 | 0.357 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 6301 | 17415 | 5454 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 6301 | 17467 | 6166 | 6546 | N/A | N/A | N/A | 3.754 | N/A |
| B0 | 6301 | 17413 | 5476 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 6301 | 18071 | 5470 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 6301 | 0.000 | 0.000 | 308.890 | 312.616 | 18.684 | 173.985 | 173.798 | 64698 | 0.375 | 0 |
| A1 | 6301 | 0.000 | 0.000 | 310.453 | 314.436 | 22.144 | 174.326 | 174.104 | 64698 | 0.375 | 65460 |
| B0 | 6301 | 0.000 | 0.000 | 310.910 | 310.913 | 0.014 | 173.786 | 173.786 | N/A | N/A | N/A |
| B1_branch | 6301 | 0.000 | 0.000 | 310.767 | 310.771 | 3.303 | 173.779 | 173.746 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
