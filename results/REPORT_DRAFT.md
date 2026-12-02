# AgentCache: final results (draft, 28/11/2026; all runs complete)

All numbers come from `results/v3/<run>/summary.csv` and `paired_speedups.csv`, built from the
Delta runs by `agentcache summarize`. `results/tables.md` has one full table per run
(`python3 results/build_tables.py`).

Notation:
- R/P = recomputed prompt tokens / prompt tokens (lower is better).
- Speedup = B0 wall time / policy wall time, paired by task, geometric mean, 95% bootstrap CI over tasks (>1 = faster).
- Budgets are KV-token caps. The fraction is either of the workload's working set ("ws") or of the B_max measured on the same GPU ("Bmax").

## Setup actually run

- **Engine:** SGLang with the AgentCache plugin (`--radix-cache-backend agentcache`), patch `sha256:bb9488647d2345047937`.
  - Every policy of a paired run uses the same engine build and the Python radix-tree core.
- **Model and serving:** Qwen2.5-Coder-7B-Instruct, BF16, context 16,384, concurrency 1, 128 output tokens.
- **Workloads:** 10 tasks per workload. Cell order and trace order are shuffled per repeat. Warm-up and cache flush before each cell.
- **Seeds:** 3 seeds (100/101/102) for E1, E3 and E4 and for the real-trace evaluation set; 1 for E2 (see deviations).
- **GPUs:** NVIDIA A100-SXM4-40GB (Delta A100x4 and A100x8 nodes, same model) for E1, E3, E4, Table 1 and the E2 baseline/paper/revisit runs. A40-48GB for E0_ac, the linear control_ac, the real traces and eight E2 AgentCache points; H200 for the E2 AgentCache base point.
  - The two policies being compared in one cell always ran on the same GPU type.
- **Policies (Table 1):**
  - B0 LRU;
  - B1 session-aware;
  - B1_branch, one session per branch (control);
  - B2 HiCache;
  - B3 session + HiCache;
  - A0 AgentCache, GPU only;
  - A1 AgentCache + CPU tier (2x GPU KV);
  - A0-prio, priority-only ablation (closed branches are evicted first but never freed).

## RQ3 / E0: exactness and corner cases

**GPU acceptance tests (patch bb94…, provenance `agentcache_acceptance_24541792.json`): 29/29 cases pass.**
- Plans covered: a0 14 cases, a1 12, a1-sync 2, a0-prio 1.
- The midterm's corner cases are included:
  - nested forks, cascade close, split after fork, duplicates;
  - close then reopen, missing close, many open/close cycles;
  - abandon while running, abandon during a CPU->GPU load, cancellation during a copy;
  - host-tier exhaustion.

The two earlier patch versions failed and are not used:
- the Rust tree core lacked `_node_arena`;
- the A1 deferred-free path left nodes behind.

**E0 output check at the tightest budget (25% ws):**
- Every policy stays within the no-reuse reference's own run-to-run envelope.
- Max |Δ logprob| is 0.046 for A0/A1 and 0.046 for B0 (top-20 logprobs, see deviations).
- 0 failed requests in every run.

## RQ1 / E1: memory pressure (synthetic branching, ws basis, 3 seeds, A100)

| Budget | B0 R/P | A0 R/P | A1 R/P | B1_branch R/P | A0 speedup | A1 speedup | B1_branch speedup |
|---|---:|---:|---:|---:|---|---|---|
| 25% ws | 0.318 | 0.299 | 0.296 | 0.299 | 1.001 [0.999, 1.002] | 0.995 [0.994, 0.997] | 1.003 [1.002, 1.004] |
| 50% ws | 0.301 | 0.296 | 0.296 | 0.295 | 0.998 [0.997, 0.999] | 0.993 [0.992, 0.993] | 1.001 [1.000, 1.002] |
| 100% ws | 0.295 | 0.296 | 0.296 | 0.295 | 0.996 [0.996, 0.997] | 0.991 [0.991, 0.991] | 0.999 [0.999, 1.000] |

- **Under pressure, AgentCache cuts recomputation by ~6% relative to LRU (0.318 → 0.299), but turns no faster.**
  - It reclaims ~31% of prompt tokens as freed closed-branch state.
  - The simpler one-session-per-branch control gets the same R/P and is marginally faster.
- Recomputation is a small part of wall time at concurrency 1: switch TTFT is ~160 ms for every policy. So fewer recomputed tokens do not show up as end-to-end speedup.

**Table 1 at the midterm's literal budgets (25/50/100% of B_max = 316,167 tokens, 3 seeds, A100):**
- R/P = 0.295 for all seven policies (B0, B1, B1_branch, B2, B3, A0, A1).
- Total trace wall time per cell (10 tasks x 3 seeds) is about:
  - 1,340 s for B0 / B1 / B1_branch;
  - 1,346–1,349 s for B2 / B3;
  - 1,344 s for A0;
  - 1,351 s for A1.
- A single agent's working set fits in GPU memory here, so there is nothing to win (RQ4).

## RQ2 / E3: CPU tier, attribution

- **A1 vs B2 (HiCache) shows that every R/P gain of A1 comes from the CPU tier.**
  - In E2, A1 equals B2 exactly: depth 1 0.423 vs 0.423; branching 2 0.319 vs 0.319.
  - With an 8,192-token observation, A1 saves R/P against B0 (0.656 vs 0.746). B2 was not run at that point; given the other two points, the same is expected.
- **The A1 CPU tier costs 0.5–0.9% wall vs B0** (E1 table), with 79 GB of backups per cell and server RSS of 6.6–10.3 GiB.
- Hits served from the CPU tier are rare (HC/P ≤ 0.004 in E1; the load-back counters are N/A, i.e. unknown, in these runs), so they cannot offset the backup cost on these workloads.
- **Priority-only ablation:** R/P 0.303 / 0.295 at 25 / 50% ws, against 0.299 / 0.296 for full A0. Freeing closed branches is worth ~0.003 R/P at 25% ws.
- **Synchronous transfers (e3_sync, A1 with blocking copies, 3 seeds):** wall 1,350.7 / 1,349.9 s at 25 / 50% ws, against 1,351.7 / 1,350.5 s for asynchronous A1. Switch TTFT p50 is ~159 ms either way and R/P is the same.
  - Asynchronous transfers bring nothing measurable, because CPU-tier traffic on the critical path is rare (HC/P ≤ 0.004).
- E3's A0/A1 cells are the A0/A1 cells of E1 (identical config, budgets 25/50% ws, 3 seeds, same GPU model), so they were not run twice.

## RQ4 / E2, E4, real traces: when AgentCache is useless

**E2 sweep (one factor at a time around depth 2 / branching 4 / observation 2,048; 50% ws budget):**
- A0 speedup vs B0 stays in 0.991–1.005 at every point.
- ΔR/P vs B0 is at most 0.013 (payload 6,144) and 0 for branching 1, the linear control and depth 3.
- Paper default 4×4 tree (3 tasks, 25% ws, ~744k-token working set): R/P 0.173 for all; A0 0.994 [0.994, 0.995], A1 0.991 [0.990, 0.993], B1_branch 1.000.
- **No revisits (revisit 0.0, 50% ws, A100):** nothing to reuse. R/P is 0.362 for A0/A1 and 0.361 for B0/B1_branch.
  - AgentCache is only overhead here: A0 0.993 [0.992, 0.993], A1 0.986 [0.986, 0.986], B1_branch 0.996.

**E4, perturbed close events (half dropped, the rest delayed; 25 / 50% ws, 3 seeds):**

| | 25% ws | 50% ws |
|---|---:|---:|
| A0 R/P | 0.310 | 0.299 |
| A1 R/P | 0.299 | 0.295 |
| B1_branch R/P | 0.325 | 0.295 |
| B0 R/P (E1) | 0.318 | 0.301 |

- AgentCache degrades gracefully: it still sits below B0 and loses about half of its gain.
- One session per branch becomes worse than LRU at 25% ws when closes are missing.
- 0 failures.

**Real SWE-agent trajectories (SWE-bench Lite, append-only; 15 eval tasks, 3 seeds):**
- R/P = 0.091 for every policy; speedup 0.999–1.001.
- AgentCache reclaims ~10% of prompt tokens but nothing needed them back.

## Deviations from the midterm protocol

1. **Hardware.** We used A100-SXM4-40GB instead of L40S, because Delta has no L40S.
   - E0_ac, linear_ac, the real traces and eight E2 AgentCache points ran on A40-48GB, the E2 AgentCache base point on H200.
   - Within each point all policies ran on the same GPU, so every paired comparison uses one GPU type.
2. **Default tree depth 2 instead of 4.**
   - A depth-4 cell costs ~12x a depth-2 cell (~4,200 requests), weeks of GPU for the whole protocol.
   - The full 4×4 default was measured separately on 3 tasks; its CIs are already within ±0.1%.
   - Depths 1, 2, 3 and 4 are all measured.
3. **Observation 8,192 tokens only at depth 1.**
   - At depth ≥2 it exceeds the 16,384 context the midterm fixes (2,048 + 2 × 8,320 > 16,384).
   - The 512 / 2,048 / 6,144 sweep covers the trend at depth 2.
4. **E2 at one seed instead of three.**
   - Paired task-level CIs are already narrow (see `results/tables.md`).
   - Three seeds would add ~2 GPU-days.
5. **E0 compares top-20 logprobs, not full logits.** SGLang does not expose logits. The tolerance is the no-reuse reference's own run-to-run envelope.
6. **Budgets.** E1 reports both bases:
   - the midterm's % of B_max, where nothing is under pressure;
   - % of the working set, where pressure exists.
7. **E3 reuses the E1 A0/A1 cells** (same configuration).
