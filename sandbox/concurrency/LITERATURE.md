# Prior work for the concurrency hypothesis (checked 28/11/2026; Scholar + arXiv/OpenReview/NeurIPS pages)

Hypothesis: lifecycle-aware eviction gives no gain with one agent (working set fits) but helps when many agents share one KV pool.

| Paper | Status | What it shows for us |
|---|---|---|
| KVFlow (Pan et al.) arXiv 2507.07400 | NeurIPS 2025 (peer-reviewed) | SGLang radix tree, workflow-aware eviction of KV nodes + CPU prefetch; up to 1.83x single workflow (large prompts), 2.19x with many concurrent workflows vs HiCache. Pressure forced by 8192-token prefixes / 64 concurrent workflows. No concurrency or cache-size sweep. |
| PBKV (Zheng et al.) arXiv 2605.06472 | preprint | Closest to our A0/PRIO: "lifecycle-aware eviction" evicts caches of finished workflows first. Pressure created by setting the number of concurrent workflows (24-72). Hit rate 27% -> 45% vs LRU (Qwen3-32B). "Below 60 workflows, evictions are too rare to differentiate any policy" = our concurrency-1 null result. |
| TokenCake (Bian et al.) arXiv 2510.18586 | preprint (repo says EuroSys'27) | Multi-agent KV contention; up to 47% lower latency vs vLLM only in memory-constrained settings. |
| Continuum (Li et al.) arXiv 2511.02230 | ICLR 2026 | KV TTL pinning across tool calls; gains grow with turns and load. |
| InferCept (Abhyankar et al.) arXiv 2402.01869 | ICML 2024 | Preserve/discard/swap per intercepted request; motivated by many concurrent requests competing for memory. |
| KV residency in production agentic workloads (Arya et al., Microsoft) arXiv 2610.22863 | preprint | At 1/10 of peak demand LRU recomputes 63% of calls vs 31% clairvoyant: the eviction choice matters only under aggregate pressure across live sessions. |
| ArborKV arXiv 2605.22... (already cited) / ETS arXiv 2502.13575 / FastTree MLSys 2025 | mixed | Tree search: branch-aware eviction / KV-sharing-aware search; single search, no multi-tenant sharing. |

Takeaway: the setting (N agents/workflows sharing one pool, pressure induced by concurrency) is the standard way this line of work evaluates; the null result at N=1 is also reported (PBKV). What is not covered: branch-abandon signals from tree-search agents under multi-tenant sharing; our sandbox test targets that gap.
