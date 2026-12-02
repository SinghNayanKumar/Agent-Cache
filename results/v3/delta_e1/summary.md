# Observed measurements

Full planned matrix completed: **True**. Planned cells: 45; observed cells: 45.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | B0 | 11446 | 799 | 0 | 156.823 | 160.799 | 0.682 | 0.000 | 0.318 |
| synthetic_branching | B0 | 22892 | 799 | 0 | 158.703 | 160.432 | 0.699 | 0.000 | 0.301 |
| synthetic_branching | B0 | 45783 | 799 | 0 | 158.285 | 160.453 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B1 | 11446 | 799 | 0 | 158.343 | 159.821 | 0.682 | 0.000 | 0.318 |
| synthetic_branching | B1 | 22892 | 799 | 0 | 158.586 | 160.800 | 0.699 | 0.000 | 0.301 |
| synthetic_branching | B1 | 45783 | 799 | 0 | 158.530 | 161.553 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B1_branch | 11446 | 799 | 0 | 160.235 | 162.045 | 0.701 | 0.000 | 0.299 |
| synthetic_branching | B1_branch | 22892 | 799 | 0 | 159.046 | 160.870 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B1_branch | 45783 | 799 | 0 | 157.619 | 160.956 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B2 | 11446 | 799 | 0 | 159.178 | 161.794 | 0.682 | 0.016 | 0.301 |
| synthetic_branching | B2 | 22892 | 799 | 0 | 158.278 | 159.874 | 0.699 | 0.006 | 0.295 |
| synthetic_branching | B2 | 45783 | 799 | 0 | 158.591 | 161.481 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B3 | 11446 | 799 | 0 | 158.579 | 162.809 | 0.675 | 0.024 | 0.301 |
| synthetic_branching | B3 | 22892 | 799 | 0 | 158.132 | 160.912 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B3 | 45783 | 799 | 0 | 157.440 | 162.366 | 0.705 | 0.000 | 0.295 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 11446 | 18032 | 5502 | N/A | N/A | N/A | N/A | N/A | N/A |
| B0 | 22892 | 18008 | 5512 | N/A | N/A | N/A | N/A | N/A | N/A |
| B0 | 45783 | 18650 | 5504 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1 | 11446 | 17390 | 5500 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1 | 22892 | 18036 | 5504 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1 | 45783 | 19242 | 5510 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 11446 | 17390 | 5504 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 22892 | 18010 | 5507 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 45783 | 19242 | 5510 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 11446 | 17392 | 6753 | 21796 | N/A | N/A | N/A | 80.611 | N/A |
| B2 | 22892 | 18012 | 8006 | 45762 | N/A | N/A | N/A | 78.725 | N/A |
| B2 | 45783 | 19250 | 10508 | 45762 | N/A | N/A | N/A | 78.725 | N/A |
| B3 | 11446 | 17392 | 6750 | 21796 | N/A | N/A | N/A | 80.611 | N/A |
| B3 | 22892 | 18654 | 8009 | 45762 | N/A | N/A | N/A | 78.725 | N/A |
| B3 | 45783 | 19252 | 10515 | 45762 | N/A | N/A | N/A | 78.725 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 | 11446 | 0.000 | 0.000 | 156.823 | 156.826 | 0.086 | 1345.140 | 1345.138 | N/A | N/A | N/A |
| B0 | 22892 | 0.000 | 0.000 | 158.703 | 158.707 | 0.090 | 1340.478 | 1340.476 | N/A | N/A | N/A |
| B0 | 45783 | 0.000 | 0.000 | 158.285 | 158.288 | 0.090 | 1339.697 | 1339.694 | N/A | N/A | N/A |
| B1 | 11446 | 0.000 | 0.000 | 158.343 | 158.345 | 0.088 | 1346.077 | 1346.075 | N/A | N/A | N/A |
| B1 | 22892 | 0.000 | 0.000 | 158.586 | 158.589 | 0.089 | 1340.838 | 1340.835 | N/A | N/A | N/A |
| B1 | 45783 | 0.000 | 0.000 | 158.530 | 158.533 | 0.090 | 1340.640 | 1340.638 | N/A | N/A | N/A |
| B1_branch | 11446 | -0.019 | 0.019 | 160.235 | 160.914 | 24.630 | 1342.644 | 1341.905 | N/A | N/A | N/A |
| B1_branch | 22892 | -0.006 | 0.006 | 159.046 | 159.716 | 24.496 | 1340.224 | 1339.489 | N/A | N/A | N/A |
| B1_branch | 45783 | 0.000 | 0.000 | 157.619 | 158.364 | 25.287 | 1340.933 | 1340.175 | N/A | N/A | N/A |
| B2 | 11446 | -0.016 | 0.000 | 159.178 | 159.182 | 0.091 | 1348.308 | 1348.305 | N/A | N/A | N/A |
| B2 | 22892 | -0.006 | 0.000 | 158.278 | 158.282 | 0.091 | 1345.008 | 1345.006 | N/A | N/A | N/A |
| B2 | 45783 | 0.000 | 0.000 | 158.591 | 158.593 | 0.087 | 1346.716 | 1346.713 | N/A | N/A | N/A |
| B3 | 11446 | -0.016 | -0.007 | 158.579 | 158.583 | 0.092 | 1348.599 | 1348.596 | N/A | N/A | N/A |
| B3 | 22892 | -0.006 | 0.006 | 158.132 | 158.136 | 0.091 | 1345.594 | 1345.591 | N/A | N/A | N/A |
| B3 | 45783 | 0.000 | 0.000 | 157.440 | 157.444 | 0.090 | 1348.615 | 1348.613 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
