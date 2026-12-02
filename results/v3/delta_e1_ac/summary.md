# Observed measurements

Full planned matrix completed: **True**. Planned cells: 45; observed cells: 45.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 11446 | 799 | 0 | 159.200 | 161.296 | 0.701 | 0.000 | 0.299 |
| synthetic_branching | A0 | 22892 | 799 | 0 | 157.477 | 160.853 | 0.704 | 0.000 | 0.296 |
| synthetic_branching | A0 | 45783 | 799 | 0 | 158.666 | 161.041 | 0.704 | 0.000 | 0.296 |
| synthetic_branching | A1 | 11446 | 799 | 0 | 159.162 | 161.393 | 0.700 | 0.004 | 0.296 |
| synthetic_branching | A1 | 22892 | 799 | 0 | 159.135 | 162.099 | 0.704 | 0.000 | 0.296 |
| synthetic_branching | A1 | 45783 | 799 | 0 | 159.318 | 161.361 | 0.704 | 0.000 | 0.296 |
| synthetic_branching | B0 | 11446 | 799 | 0 | 158.643 | 161.286 | 0.682 | 0.000 | 0.318 |
| synthetic_branching | B0 | 22892 | 799 | 0 | 158.756 | 160.673 | 0.699 | 0.000 | 0.301 |
| synthetic_branching | B0 | 45783 | 799 | 0 | 157.369 | 158.840 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B1_branch | 11446 | 799 | 0 | 158.045 | 161.049 | 0.701 | 0.000 | 0.299 |
| synthetic_branching | B1_branch | 22892 | 799 | 0 | 157.864 | 160.141 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B1_branch | 45783 | 799 | 0 | 158.164 | 160.437 | 0.705 | 0.000 | 0.295 |
| synthetic_branching | B2 | 11446 | 799 | 0 | 158.428 | 161.188 | 0.682 | 0.016 | 0.301 |
| synthetic_branching | B2 | 22892 | 799 | 0 | 157.494 | 161.283 | 0.699 | 0.006 | 0.295 |
| synthetic_branching | B2 | 45783 | 799 | 0 | 157.807 | 159.369 | 0.705 | 0.000 | 0.295 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 11446 | 17390 | 5510 | N/A | N/A | N/A | N/A | N/A | N/A |
| A0 | 22892 | 18008 | 5516 | N/A | N/A | N/A | N/A | N/A | N/A |
| A0 | 45783 | 19242 | 5515 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 11446 | 17392 | 6758 | 15131 | N/A | N/A | N/A | 78.783 | N/A |
| A1 | 22892 | 18012 | 8014 | 15131 | N/A | N/A | N/A | 78.783 | N/A |
| A1 | 45783 | 19252 | 10521 | 15131 | N/A | N/A | N/A | 78.783 | N/A |
| B0 | 11446 | 17390 | 5513 | N/A | N/A | N/A | N/A | N/A | N/A |
| B0 | 22892 | 18008 | 5510 | N/A | N/A | N/A | N/A | N/A | N/A |
| B0 | 45783 | 19242 | 5513 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 11446 | 17390 | 5517 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 22892 | 18010 | 5507 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 45783 | 19242 | 5517 | N/A | N/A | N/A | N/A | N/A | N/A |
| B2 | 11446 | 17392 | 6760 | 21796 | N/A | N/A | N/A | 80.611 | N/A |
| B2 | 22892 | 18012 | 8023 | 45762 | N/A | N/A | N/A | 78.725 | N/A |
| B2 | 45783 | 19252 | 10518 | 45762 | N/A | N/A | N/A | 78.725 | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 11446 | -0.019 | 0.019 | 159.200 | 164.137 | 129.227 | 1344.992 | 1341.116 | 1373753 | 0.314 | 0 |
| A0 | 22892 | -0.006 | 0.006 | 157.477 | 162.505 | 131.163 | 1342.902 | 1338.968 | 1373860 | 0.314 | 0 |
| A0 | 45783 | 0.000 | -0.000 | 158.666 | 163.677 | 129.896 | 1344.656 | 1340.759 | 1373860 | 0.314 | 0 |
| A1 | 11446 | -0.022 | 0.018 | 159.162 | 164.194 | 138.920 | 1351.718 | 1347.550 | 1372971 | 0.314 | 1373860 |
| A1 | 22892 | -0.006 | 0.006 | 159.135 | 164.767 | 141.529 | 1350.526 | 1346.280 | 1373860 | 0.314 | 1373860 |
| A1 | 45783 | 0.000 | -0.000 | 159.318 | 164.457 | 140.363 | 1351.799 | 1347.588 | 1373860 | 0.314 | 1373860 |
| B0 | 11446 | 0.000 | 0.000 | 158.643 | 158.646 | 0.086 | 1345.769 | 1345.766 | N/A | N/A | N/A |
| B0 | 22892 | 0.000 | 0.000 | 158.756 | 158.759 | 0.089 | 1340.783 | 1340.781 | N/A | N/A | N/A |
| B0 | 45783 | 0.000 | 0.000 | 157.369 | 157.372 | 0.089 | 1339.887 | 1339.884 | N/A | N/A | N/A |
| B1_branch | 11446 | -0.019 | 0.019 | 158.045 | 158.930 | 25.177 | 1341.564 | 1340.808 | N/A | N/A | N/A |
| B1_branch | 22892 | -0.006 | 0.006 | 157.864 | 158.498 | 25.128 | 1339.421 | 1338.667 | N/A | N/A | N/A |
| B1_branch | 45783 | 0.000 | 0.000 | 158.164 | 158.888 | 25.703 | 1340.645 | 1339.874 | N/A | N/A | N/A |
| B2 | 11446 | -0.016 | 0.000 | 158.428 | 158.431 | 0.102 | 1348.382 | 1348.379 | N/A | N/A | N/A |
| B2 | 22892 | -0.006 | 0.000 | 157.494 | 157.498 | 0.087 | 1345.346 | 1345.343 | N/A | N/A | N/A |
| B2 | 45783 | 0.000 | 0.000 | 157.807 | 157.810 | 0.087 | 1346.554 | 1346.552 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
