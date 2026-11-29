# Observed measurements

Full planned matrix completed: **True**. Planned cells: 4; observed cells: 4.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 10390 | 69 | 0 | 604.137 | 605.616 | 0.253 | 0.000 | 0.747 |
| synthetic_branching | A1 | 10390 | 69 | 0 | 650.742 | 658.372 | 0.253 | 0.090 | 0.656 |
| synthetic_branching | B0 | 10390 | 69 | 0 | 603.533 | 609.334 | 0.254 | 0.000 | 0.746 |
| synthetic_branching | B1_branch | 10390 | 69 | 0 | 602.367 | 610.121 | 0.254 | 0.000 | 0.746 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 10390 | 18008 | 5493 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 10390 | 19886 | 6632 | 18830 | N/A | N/A | N/A | 20.836 | N/A |
| B0 | 10390 | 19240 | 5510 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 10390 | 18008 | 5496 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 10390 | 0.000 | -0.000 | 604.137 | 608.729 | 31.542 | 138.071 | 137.756 | 354796 | 0.653 | 0 |
| A1 | 10390 | -0.090 | -0.000 | 650.742 | 655.569 | 34.524 | 136.810 | 136.465 | 354774 | 0.653 | 354774 |
| B0 | 10390 | 0.000 | 0.000 | 603.533 | 603.536 | 0.022 | 137.761 | 137.761 | N/A | N/A | N/A |
| B1_branch | 10390 | 0.000 | 0.000 | 602.367 | 603.337 | 6.267 | 137.698 | 137.635 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
