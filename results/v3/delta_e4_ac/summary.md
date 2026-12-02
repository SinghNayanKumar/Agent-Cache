# Observed measurements

Full planned matrix completed: **True**. Planned cells: 18; observed cells: 18.
GPU per cell: NVIDIA A100-SXM4-40GB, 40960 MiB, 595.71.05

Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.
Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.
Synthetic task IDs are synthetic samples and do not support real-agent generalization.

| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic_branching | A0 | 11446 | 799 | 0 | 159.752 | 161.349 | 0.690 | 0.000 | 0.310 |
| synthetic_branching | A0 | 22892 | 799 | 0 | 159.030 | 161.328 | 0.701 | 0.000 | 0.299 |
| synthetic_branching | A1 | 11446 | 799 | 0 | 160.510 | 162.044 | 0.681 | 0.020 | 0.299 |
| synthetic_branching | A1 | 22892 | 799 | 0 | 159.572 | 161.096 | 0.701 | 0.004 | 0.295 |
| synthetic_branching | B1_branch | 11446 | 799 | 0 | 158.663 | 160.348 | 0.675 | 0.000 | 0.325 |
| synthetic_branching | B1_branch | 22892 | 799 | 0 | 159.161 | 160.769 | 0.705 | 0.000 | 0.295 |

## Memory and CPU-GPU transfers

| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 11446 | 19252 | 5507 | N/A | N/A | N/A | N/A | N/A | N/A |
| A0 | 22892 | 19252 | 5512 | N/A | N/A | N/A | N/A | N/A | N/A |
| A1 | 11446 | 19876 | 6764 | 22839 | N/A | N/A | N/A | 79.961 | N/A |
| A1 | 22892 | 18026 | 8018 | 38974 | N/A | N/A | N/A | 78.737 | N/A |
| B1_branch | 11446 | 18654 | 5508 | N/A | N/A | N/A | N/A | N/A | N/A |
| B1_branch | 22892 | 19250 | 5504 | N/A | N/A | N/A | N/A | N/A | N/A |

## Effect vs B0, lifecycle cost and AgentCache reclamation

ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). "+lifecycle" charges each request with the lifecycle calls issued right before it; wall excl. lifecycle removes their client round trips.

| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A0 | 11446 | N/A | N/A | 159.752 | 164.286 | 130.245 | 1348.509 | 1344.602 | 752268 | 0.172 | 0 |
| A0 | 22892 | N/A | N/A | 159.030 | 163.466 | 128.504 | 1344.136 | 1340.281 | 1101186 | 0.252 | 0 |
| A1 | 11446 | N/A | N/A | 160.510 | 165.158 | 136.784 | 1352.448 | 1348.344 | 735361 | 0.168 | 1087570 |
| A1 | 22892 | N/A | N/A | 159.572 | 164.002 | 136.498 | 1350.207 | 1346.112 | 1085392 | 0.248 | 1373060 |
| B1_branch | 11446 | N/A | N/A | 158.663 | 158.964 | 20.902 | 1348.918 | 1348.291 | N/A | N/A | N/A |
| B1_branch | 22892 | N/A | N/A | 159.161 | 159.438 | 21.143 | 1339.746 | 1339.111 | N/A | N/A | N/A |

## Failure records

```json
[]
```

HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);
page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes
the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.
