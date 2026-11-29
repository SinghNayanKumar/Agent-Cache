# AgentCache midterm experiments on AWS — L40S edition

Prepared 4 November 2026. This package adapts the PSC experiment harness to EC2 Docker. It does not provision or charge an AWS account automatically.

## 1. Decision: use AWS if quota and capacity are available

Use **one On-Demand g6e.2xlarge**: one NVIDIA L40S (48 GB marketed capacity), 8 vCPUs, and 64 GiB host RAM. This keeps the GPU model close to PSC and gives model loading more host RAM than g6e.xlarge (32 GiB). Do not choose G6 by mistake: G6 and G6e are different families. Avoid Spot for these first deadline-sensitive runs; interruption recovery is not implemented.

AWS can avoid the PSC queue, but credits do not guarantee a GPU quota or available capacity. Check this BEFORE spending time on installation. Leave the existing PSC submission intact until AWS is working. If you later cancel PSC baselines, remember that its afterok children will not become runnable.

### Credits, quota, and price

1. Open Billing → Credits. Open the university credit and verify that EC2 and the storage charges you plan to use are eligible, that it is active, and that the remaining credit is still $150. A screenshot showing the balance alone does not establish eligibility.
2. Select a region, initially `us-east-1` (N. Virginia).
3. In Service Quotas → Amazon EC2, inspect **Running On-Demand G and VT instances**. You need **8 available vCPUs**, after any other G/VT usage, for g6e.2xlarge. If the quota is zero, request 8. Approval is not guaranteed within your deadline. Credits do not bypass this.
4. Check the current Linux On-Demand hourly price in the launch console. No Reserved Instance or Savings Plan is needed. Confirm the chosen AMI has no additional software charge.
5. Set billing alerts, for example at $25, $50, and $100. Make sure the budget cost settings expose usage before credits; a net-cost budget can hide consumption until credits run out. Alerts are delayed notifications, not a spending cap.

Optional: upload `aws/check_account.sh` to CloudShell and run:

```bash
bash check_account.sh us-east-1
```

This retrieves the quota, supported zones, and live On-Demand price through AWS APIs. It needs read permissions for EC2, Service Quotas, and Pricing. A supported zone is not a capacity guarantee. If launch reports insufficient capacity, try another offered zone in the same region; verify no instance launched before trying again. A quota error requires a quota change, not another zone.

### Budget worksheet

Let **R** be the hourly instance rate shown by AWS. Keep $30 of the $150 aside for storage, public IPv4, transfers, and mistakes; the remaining compute allowance is approximately **120 / R hours**. This is a planning limit, not a guaranteed bill.

| Total instance-on time | Compute estimate |
|---|---:|
| 4 hours | 4 × R |
| 8 hours | 8 × R |
| 12 hours | 12 × R |

For illustration only, if the console says $2.50/hour, those are $10, $20, and $30; $120 covers 48 hours. That is not a verified instance quote. Setup, image download, model download, and idle time all count while EC2 is running. Experiment runtime is still unmeasured: the successful PSC pilot does not establish the duration of the full matrix.

## 2. Launch one EC2 instance

Use the EC2 console:

- Name: `agentcache-midterm`.
- AMI: a current **AWS-published Deep Learning Base OSS Nvidia Driver GPU AMI, Ubuntu 22.04, x86_64**, with support for G6e. Verify the publisher and AMI details; do not select an unrelated Marketplace image. Use a recent driver because the SGLang container may require a recent CUDA driver.
- Instance: `g6e.2xlarge`, On-Demand, quantity 1.
- Key pair: create/download a `.pem` SSH key and keep it private.
- Networking: a public subnet with Internet access and a public IPv4 address. Allow inbound SSH TCP 22 from **My IP** only. No inbound 30000, 8000, or Jupyter port is needed. The model server stays inside Docker on loopback.
- Storage: **200 GiB gp3 EBS root volume**, encrypted. This holds Docker layers, model cache, code, and outputs. Check free space during setup. Do not use instance-store NVMe for the only copy of your results.
- Advanced details: set **shutdown behavior = Stop**, not Terminate. Require IMDSv2. No broad IAM role or AWS credentials inside the instance are needed for this workflow.

Wait for status checks, then use the SSH example shown under Connect. If capacity or quota blocks launch, AWS is not an immediate solution yet.

## 3. Upload and connect

Download and unzip this package on your Windows machine. In PowerShell, replace the key path and public IP:

```powershell
scp -i "C:\path\agentcache.pem" -r .\AgentCache_AWS_L40S ubuntu@PUBLIC_IP:~/
ssh -i "C:\path\agentcache.pem" ubuntu@PUBLIC_IP
```

On EC2:

```bash
cd ~/AgentCache_AWS_L40S
sudo apt-get update
sudo apt-get install -y tmux unzip
sudo systemctl start docker
nvidia-smi
sudo docker info
bash aws/arm_stop.sh 240
```

The last command schedules a shutdown in **four hours**, including setup time. Confirm the instance's shutdown behavior is Stop first. It can interrupt unfinished work. It is a safety timer, not a billing guarantee; verify the instance reaches Stopped in the console. Re-arm after every start. To replace the timer deliberately:

```bash
sudo shutdown -c
bash aws/arm_stop.sh 240
```

Files on EBS survive stopping. Running processes do not. EBS still incurs storage charges while stopped.

## 4. Install the engine once; pin the container

```bash
bash aws/pull.sh lmsysorg/sglang:latest
cat provenance/image.txt
bash aws/container.sh python3 aws/preflight.py
```

The first command resolves `latest` once and writes its immutable repository digest. Later commands use that digest, not a moving tag. There is no separate Python venv: Python, PyTorch, and SGLang run inside Docker. Unlike PSC's Apptainer workflow, Docker does not need to convert the image to SIF.

If you know the exact original PSC OCI repository digest, you may supply it instead. A SIF file checksum is NOT an OCI image digest. Using the same `latest` tag on another day does not prove identical software.

Preflight checks one L40S, CUDA access, BF16 matrix multiplication, and the server flags the harness uses. It does not prove native API compatibility; the pilot does that. If the container needs a newer driver, stop and choose a compatible current DLAMI/container pair; do not repeatedly change versions during an experiment matrix. Preserve the error and pinned digest.

Check available disk space with `df -h /` and Docker usage with `sudo docker system df`. Do not delete the pinned image or model cache while runs are active.

## 5. Download the model and make traces

For continuity, you can copy PSC's `provenance/model.json` here **before** preparation; preparation re-downloads that immutable revision and updates its local path. Without that file it resolves a model revision once and records it. The AWS and PSC revisions may then differ and must be reported separately.

```bash
CPU_ONLY=1 bash aws/container.sh python3 aws/prepare.py
CPU_ONLY=1 bash aws/container.sh bash aws/make_traces.sh
CPU_ONLY=1 bash aws/container.sh python3 -m agentcache plan \
  --config configs/aws_baselines.json --traces traces/aws_branching.json
```

These tasks do not need a GPU, although the EC2 instance is still billed. Preparation refuses to overwrite existing generated configs. If the model download is interrupted before configs are written, rerun preparation to reuse the download cache. Inspect partially generated files before retrying other setup steps.

Defaults match the PSC scaffold: Qwen2.5-Coder-7B-Instruct, BF16, serial requests, KV token caps 8192 and 16384, and three repetitions. No quantization change is introduced.

| Mode | Policies | KV caps | Repeats | Tasks per cell | Cells |
|---|---|---|---|---|---|
| pilot | B0 | 4096 | 1 | 2 | 1 |
| baselines | B0, B1 | 8192, 16384 | 3 | 10 branching | 12 |
| reference | NC, caching disabled | 8192, 16384 | 3 | 10 branching | 6 |
| linear | B0, B1 | 8192, 16384 | 3 | 10 linear | 12 |

B0 is ordinary radix LRU. B1 retains an agent session until completion. NC supplies an uncached comparison. The workload is synthetic; “heldout” is a generator split label, not evidence of real-agent evaluation. Each cell restarts the server and isolates tasks by cache reset.

## 6. Run and inspect the pilot

Use tmux so an SSH disconnect does not stop the work:

```bash
tmux new -s agentcache
bash aws/run.sh pilot
ls -td analysis/aws_pilot_*
cat analysis/aws_pilot_*/summary.md
cat logs/aws_pilot_*.elapsed_seconds
```

Look for a completed matrix, zero failed cells/requests, and valid timings. A successful pilot creates `provenance/pilot.ok`. If it fails, inspect its `logs/*.log`, `runs/*/*/server.log`, and `status.json` before spending more GPU time. Unsupported engine features are unavailable measurements, not improvements or zero-cost outcomes.

Detach with Ctrl+B, then D. Reattach with `tmux attach -t agentcache`. tmux survives SSH loss, not EC2 stop/reboot.

## 7. Run the full matrix

Check the remaining shutdown timer and your budget first. The following sequential run keeps one GPU instance throughout; there is no Slurm queue between modes:

```bash
bash aws/run_all.sh
```

Or run modes individually:

```bash
bash aws/run.sh baselines
bash aws/run.sh reference
bash aws/run.sh linear
```

Use either approach, not both. A file lock prevents simultaneous GPU runs through these scripts. Each invocation creates a fresh timestamped output directory; it does not overwrite a prior run or resume one. `run_all.sh` stops on failure. After a failure, do not restart all completed modes unnecessarily: rerun only the affected mode into a new directory after diagnosing it. Do not cherry-pick successful requests from failed runs.

The wrapper logs elapsed seconds including server startup and summarization preparation, and attempts a summary after ordinary run errors. A forced poweroff may prevent final cleanup; summarize those directories later and label them incomplete. There is no automatic checkpoint/resume implementation.

Monitor from a second SSH session:

```bash
cd ~/AgentCache_AWS_L40S
nvidia-smi
ls -t logs/*.log | head
# Substitute a specific log from the command above:
tail -f logs/ACTUAL_RUN_NAME.log
```

After baselines complete, use its measured elapsed time to budget the remaining modes. Do not extrapolate a full run from the pilot's per-request latency alone: model/server startup is repeated for every cell.

## 8. Collect results and stop billing for compute

After runs have finished, on EC2:

```bash
cd ~/AgentCache_AWS_L40S
tar -czf ../agentcache-aws-results.tgz runs analysis logs provenance configs traces
```

In local PowerShell:

```powershell
scp -i "C:\path\agentcache.pem" ubuntu@PUBLIC_IP:~/agentcache-aws-results.tgz .
```

Verify the archive downloaded and opens. Then stop the instance in EC2 and verify its state is **Stopped**. Closing SSH does not stop billing. Keep the EBS volume only as long as needed; it continues billing. After results are backed up and you no longer need the environment, terminate the instance and check for retained EBS volumes, snapshots, and allocated public addresses. Stopping/restarting may change the public IP; reconnect using the current one and re-arm the timer.

Keep AWS results under AWS labels. The same L40S does not make PSC and AWS latency directly interchangeable: record host RAM/CPU, driver, image digest, model revision, configuration, and trace hashes. Compare B0/B1 within the same AWS setup; do not combine the PSC pilot and AWS full runs into one statistical sample.

## 9. Final protocol (E0–E4)

Everything below runs with the same harness: serial replay, server restart per cell, cache reset per task, greedy decoding with fixed output lengths. Table 1 policies map to engine flags as follows (verified against SGLang v0.5.23, where HiCache is part of `UnifiedRadixCache`, so B3 = session + HiCache is a valid combination):

| ID | Engine configuration | Lifecycle events sent |
|---|---|---|
| NC | `--disable-radix-cache` | none |
| B0 | radix cache, LRU | none |
| B1 | `--enable-session-radix-cache`, one session per task | close at task end |
| B1_branch | session radix cache, one session per branch | `/close_session` on abandon |
| B2 | `--enable-hierarchical-cache --hicache-ratio 2 --hicache-write-policy write_through --hicache-io-backend kernel` | none |
| B3 | B1 + B2 | close at task end |
| A0 | AgentCache patch, GPU only | every event via `/agentcache/event` |
| A1 | AgentCache patch + HiCache host tier | every event |

`verify_server` reads `/server_info` and refuses to measure a cell whose effective KV cap, radix/session flags or HiCache ratio/write policy/IO backend differ from the request (SGLang can silently rewrite HiCache layout/IO options).

### Budgets: why `working_set`, not raw B_max

The paper sets budgets at 25/50/100 % of B_max. With Qwen2.5-Coder-7B on one L40S at `mem_fraction_static=0.8`, B_max is in the hundreds of thousands of tokens (measure it with `bash aws/run.sh calibrate`), while one task's distinct KV footprint is tens of thousands and tasks are isolated by cache reset. 25 % of B_max would therefore produce no eviction at all and E1 would measure nothing. The final configs use `budget_basis: "working_set"`: each fraction multiplies the largest per-task distinct KV footprint of the manifest (prompt trie plus generated tokens, `validate` reports it as `max_task_working_set_tokens`). `budget_basis: "bmax"` with `bmax_file: "provenance/bmax.json"` reproduces the paper's literal definition; report both if space allows. A cap below the largest single request is rejected as infeasible.

Exception: on workloads whose working set is about one request (branching 1, the linear control) no fraction can create pressure without being infeasible. `aws_final_e1_linear` and `aws_final_e2` set `budget_floor: "largest_request"`: such a cap is raised to the tightest feasible value, and the plan records `budget_clamped: true` and the `effective_fraction` (0.89 for the linear control, 0.96 for branching 1). Report these points as "tightest feasible", not as 50 %.

### Workload deviations from the paper text (state them in the report)

- The paper describes depth-4 trees with 4 children (340 explored nodes per task) and observations up to 8,192 tokens. The 4×4 tree fits the 16,384 context (2,048 + 4 × 2,176 = 10,752) but costs ~4,200 requests per cell (about 12× the depth-2 tree), so the main sweep (`configs/e2_sweep.json`) uses base depth 2 with a depth axis 1/3, and the paper's own 4×4 point runs once per policy on 3 tasks (1,261 requests) as `e2_paper_ac` (`traces/e2_paper/depth_4.json`, budget 0.25 because 0.5 of its ~744k-token working set exceeds the GPU's KV capacity). An 8,192-token observation exceeds the context from depth 2 on (2,048 + 2 × 8,320 = 18,688): the sweep's payload axis stops at 6,144 and the 8,192 point runs at depth 1 (`traces/e2_paper/payload_8192_depth_1.json`).
- The midterm generator (`make-traces`) is depth 1 with a 100 % revisit rate; it is kept unchanged to reproduce the midterm manifests. The new `make-tree` generator (`tree-v1`) implements depth, branching and a revisit probability, deciding abandon vs suspend when a subtree finishes (never from future knowledge).
- Requests per cell for the sweep (10 tasks each): base 269, branching 1/2/8 = 46/94/897, payload points 269, revisit 0/0.5 = 220/314, depth 1/3 = 69/1,065, linear control 50 — about 3,560 per (policy, repeat). `agentcache plan` prints exact counts and generated tokens; time one cell before committing GPU hours.

### Paper alignment added on 25/11 (state in the report)

- **Real traces** (paper §4.1): 20 resolved SWE-agent trajectories on SWE-bench Lite from the public SWE-bench experiments submission `evaluation/lite/20240620_sweagent_claude3.5sonnet` (`aws/extract_swe_lite.py`, deterministic sha256 order), split 5 debugging/tuning (`traces/real_lite_dev.json`, mode `real_dev_ac`) + 15 evaluation (`traces/real_lite_eval.json`, mode `real_ac`). Each record keeps source URL, trajectory sha256, agent/model and tool-call output sizes. The logs contain no branching events, so they replay as linear (append-only) traces.
- **Suspend under pressure** (§3.4): A1 no longer moves a suspended branch on suspend; its exclusive nodes go to the front of SGLang's own LRU eviction, so they leave the GPU (to the host copy kept by write-through) only when memory is needed, before any live node.
- **Cascade close** (§3.3): `abandon` with `"cascade": true` also closes the branches forked from it; default unchanged.
- **Priority-only ablation** (§4.2): `--agentcache-priority-only` (mode `e3_prio`): closed branches are never freed, only evicted first.
- **Literal B_max budgets** (§4.3): `e1_bmax_ac` runs 25/50/100 % of B_max measured on the same GPU (`calibrate_ac`); expected to show no pressure (RQ4).
- **Logit error** (§3.6): SGLang returns no full-vocabulary logits; E0 compares sampled-token and top-20 log-probabilities (`max_abs_topk_logprob_diff`).
- **Long cells on 1 h jobs**: the runner checkpoints every cell per task (`tasks_done.jsonl`); the cache is reset before each task, so a cell resumed in the next Slurm job is the same measurement (finished tasks kept, the interrupted one rerun from its start).
- **Tree core**: SGLang 0.5.23 defaults to a Rust radix-tree core; the plugin needs the Python one (node arena, parent links, LRU timestamps), so the `agentcache` backend forces it and every paired (`*_ac`) config sets `SGLANG_UNIFIED_RADIX_TREE_CORE_BACKEND=python` for all policies (`engine_env`): A0/A1 and baselines differ only in policy. The standalone baseline runs (e0/e1/e2/e4) keep the default Rust core and are not compared with A0/A1.
- **Hardware**: NCSA Delta A100/A40 instead of the AWS L40S; every comparison is within one run, on one GPU.

### Measurements added for the final report

- **HG/P, HC/P, R/P** from `meta_info.cached_tokens_details` (device vs host hits); R/P = (prompt − cached)/prompt. Missing values are reported as unknown, never zero.
- **Memory**: `memory.jsonl` per cell, sampled every 0.5 s: `nvidia-smi` memory (process level, includes the preallocated pool, so it does not measure freed KV), server process-group RSS (contains the host KV pool), and Prometheus gauges (`token_usage`, `hicache_host_used_tokens`, ...).
- **CPU↔GPU transfers**: per-task deltas of `load_back_tokens/bytes/duration`, `hicache_backup_tokens/bytes/duration` and `evicted_tokens`, scraped at task start and end. `summary.md` reports load-back GB, mean load-back latency and effective GB/s.
- **E0 numerics**: `correctness_top_logprobs` switches requests to non-streamed with `return_logprob`; `compare --logprob-atol` checks sampled-token logprobs, and `aws/check_e0.py` uses the B0-vs-NC error (upstream's own caching) as the tolerance envelope. Timing from E0 runs is not reported.
- **E4**: `perturb` withholds/delays close events without changing any prompt; `compare --match request_order` checks outputs against the unperturbed run.

### Commands (after sections 4–5)

```bash
CPU_ONLY=1 bash aws/container.sh python3 aws/prepare_final.py
CPU_ONLY=1 bash aws/container.sh bash aws/make_traces_final.sh
bash aws/run.sh final_pilot   # B2/B3 smoke test: flags, host tier, metrics
bash aws/run.sh calibrate     # B_max -> provenance/bmax.json
bash aws/run.sh e0            # correctness at the tightest budget, then check_e0.py
bash aws/run.sh e1            # memory pressure, Table 1 matrix
bash aws/run.sh e1_linear     # negative control
bash aws/run.sh e2            # one run per sweep manifest
bash aws/run.sh e4            # perturbed close events (B1_branch now; A0/A1 when patched)
```

E4 verdict, comparing outputs with the unperturbed E1 run of the same policy:

```bash
python3 -m agentcache compare --reference runs/E1_RUN --candidate runs/E4_RUN --policy B1_branch \
  --reference-policy B1_branch --match request_order --out analysis/e4_B1_branch.json
```

### Running on NCSA Delta (no AWS)

`delta/container.sh` is the Apptainer equivalent of `aws/container.sh` (image `sglang-v0.5.23-cu130.sif`; pull it with `APPTAINER_TMPDIR=/tmp/...`, which is about 10× faster than building on `/work`). Batch GPU queues can wait days near the end of term, while interactive partitions start sooner but allow one job per user and at most 1 h. So `delta/chain.sh` runs on a login node inside `tmux`, submits one job at a time, and resumes the same run until it completes: `agentcache run --resume --deadline` skips finished cells, stops before a cell that would not fit in the remaining time (exit 75), and moves interrupted cells to `_interrupted/` (never analysed). Each cell records its GPU, node and Slurm job; `summary.md` warns if a run mixed GPU models.

```bash
tmux new -d -s ac_int 'CHAIN=int PARTITION=gpuA100x4-interactive bash delta/chain.sh final_pilot calibrate e0 e1 e1_linear e4'
tmux new -d -s ac_pre 'CHAIN=pre PARTITION=gpuA100x4-preempt TIME=06:00:00 MEM_GB=24 WAIT_FOR=final_pilot bash delta/chain.sh e2'
tail -f logs/chain_int.log logs/chain_pre.log
```

Both chains use A100-40GB nodes, so latency is comparable across experiments. Results are not comparable with the midterm L40S numbers; B0/B1 are rerun on Delta for that reason.

A0/A1 and E3 need the engine patch (`docs/ENGINE_INTEGRATION.md`); `prepare_final.py` adds them to the configs only after `provenance/agentcache_patch.txt` pins it.

## 10. Scope and validation

The harness now covers B0–B3, B1_branch, NC, memory/transfer profiling and the E0–E4 workflow. It does **not** contain the AgentCache engine patch (A0/A1): their configs refuse to run until a patch commit is pinned and `/agentcache/capabilities` answers. The CPU registry is a reference ownership model, not a GPU implementation. Client timings and native cached-token fields do not establish physical GPU memory savings.

Local checks: unit tests and shell syntax checks run without a GPU. Engine APIs, HiCache behaviour and runtime must be validated on the GPU host, starting with `final_pilot`.

```bash
python3 -m unittest discover -s tests -v
```

## Sources checked for this adaptation

- GPU specifications: https://aws.amazon.com/ec2/instance-types/accelerated-computing/
- Regional EC2 quotas: https://docs.aws.amazon.com/ec2/latest/instancetypes/ec2-instance-quotas.html
- DLAMI release example (choose a current compatible release): https://docs.aws.amazon.com/dlami/latest/devguide/aws-deep-learning-ami-gpubaseoss-ul2204-2026-08-19.html
- Credit terms: https://aws.amazon.com/awscredits/
- Pricing: https://aws.amazon.com/ec2/pricing/on-demand/
- Shutdown behavior: https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/Using_ChangingInstanceInitiatedShutdownBehavior.html
- Stop and storage billing: https://aws.amazon.com/ec2/faqs/
- Official SGLang Docker image instructions: https://github.com/sgl-project/sglang
