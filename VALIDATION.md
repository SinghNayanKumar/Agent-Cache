Local validation: 15 existing pipeline tests passed; all AWS shell scripts passed bash -n; all Python files parsed successfully. No AWS resources were launched. Docker and GPU execution require the documented EC2 pilot. The core measurement harness is unchanged from the PSC package.

## Final-protocol extensions (branch `samuel`, 24 Nov 2026)

Local CPU validation only: `python3 -m unittest discover -s tests` runs 50 tests, all passing.

- `tests/test_extensions.py`: tree/sweep generators, working-set accounting, E4 perturbation (prompts unchanged, every close kept, final close last), chat-trajectory conversion including serialization rewrites, budget resolution (working_set/bmax, page rounding, infeasible caps), policy-to-flag mapping for NC/B0–B3/A1, HiCache `server_info` verification, Prometheus parsing, tier accounting, non-streamed logprob client, transfer deltas, logprob tolerance and E4 request-order matching.
- `tests/test_e2e.py`: complete `agentcache run` → `summarize` → `compare` against `tests/fake_engine` (a CPU stand-in for `sglang.launch_server` with SGLang field names), covering server restart per cell, verification failure handling, the memory sampler, HiCache host hits and load-back counters, and E0 logprob runs.

Not validated locally: real SGLang behaviour (HiCache flags, `cached_tokens_details`, Prometheus names under the pinned image), GPU memory numbers and timing. Engine field names were checked against SGLang v0.5.23 source (`server_args`, `mem_cache/registry.py`, `observability/metrics_collector.py`); `final_pilot` must confirm them on the GPU host before E0–E4. A0/A1 (engine patch) are not implemented.
