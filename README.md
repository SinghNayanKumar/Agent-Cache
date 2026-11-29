# AgentCache

Branch-lifecycle-aware KV cache management for multi-turn tool agents, as an SGLang plugin
(11-868 LLM Systems project, Nayan Singh and Samuel Giovanetti).

- Final report: [`report/agentcache_final.pdf`](report/agentcache_final.pdf) (source `report/agentcache_final.tex`).
- Results: [`results/`](results/README.md), one folder per run under `results/v3/`.

## Layout

| Path | Content |
|---|---|
| `engine/agentcache_sglang/` | The SGLang plugin (A0/A1): `--radix-cache-backend agentcache`, `/agentcache/event` lifecycle API |
| `engine/acceptance.py` | GPU acceptance tests of the plugin (29 cases, E0 corner cases) |
| `agentcache/` | Harness: trace generation (`traces.py`), replay runner (`runner.py`), HTTP client, analysis (`analysis.py`) |
| `aws/` | Container-side entry points: `prepare_final.py` (writes every final config), `run.sh MODE`, trace extraction |
| `delta/` | NCSA Delta Slurm drivers: `multi2.sbatch` (one mode per GPU lane, per-mode locks), `multichain2.sh`, `lanes_*.txt` |
| `configs/` | `final.json` (shared protocol), `aws_final_*.json` (one per experiment), `e2_sweep.json`, `seeds/` |
| `provenance/` | Engine image digest, model revision, plugin patch id, B_max calibration, acceptance results |
| `tests/` | CPU tests (fake engine, plugin unit tests, end-to-end pipeline) |
| `results/` | Summaries of all 38 Delta runs, generated tables and figure data |
| `report/` | Final report (MLSys 2024 template) |
| `docs/` | Trace schema, engine integration notes, the original AWS L40S setup guide (`AWS_L40S_SETUP.md`, §9 = final protocol) |

## Reproducing on Delta

All experiments ran on NCSA Delta (allocation `bjyy`), in the pinned SGLang container
(`provenance/image.txt`) with Qwen2.5-Coder-7B-Instruct (`provenance/model.json`).

1. Configs: `bash delta/container.sh python3 aws/prepare_final.py` (never overwrites an existing config).
2. One experiment: `bash aws/run.sh MODE` inside a GPU job, e.g. `e1_ac`, `e2_ac_tail`, `e3_sync`, `e4_ac`, `real_ac`.
   The runner resumes interrupted cells (finished tasks are kept).
3. Many experiments on interactive partitions (1 job per partition, 30-60 min each):
   `PARTITION=gpuA100x4-interactive GPUS=1 MEM_GB=96 bash delta/multichain2.sh delta/lanes_a100.txt` in tmux.
   B3 at 1.0 B_max needs `MEM_GB=96` (36 GB of host KV).
4. Summaries: `results/v3/run_all.sh` on Delta (`agentcache summarize` per run), then copy `analysis/v3/` here.
5. Tables and figures: `python3 results/build_tables.py` and `python3 results/make_figure_data.py`,
   then `cd report && latexmk -pdf agentcache_final.tex`.

Raw runs (per-request logs, ~4.1 GB) and traces (~2.6 GB) stay on Delta under
`/work/nvme/bjyy/sgiovanetti/Agent-Cache/{runs,traces}`. Superseded scripts and configs are in `attic/` there.

## CPU tests

`python3 -m unittest discover tests` (no GPU; uses `tests/fake_engine`).
