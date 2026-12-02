#!/usr/bin/env bash
# GPU acceptance suite for the A0/A1 SGLang plugin (engine/acceptance.py). On pass it writes
# provenance/agentcache_patch.txt; then run aws/prepare_final.py to create the A configs.
# Usage: sbatch -p gpuA40x4-interactive --time=00:59:00 --mem=24g delta/acceptance.sbatch [--only a0]
#SBATCH --account=bjyy-delta-gpu
#SBATCH --partition=gpuA40x4-interactive
#SBATCH --nodes=1
#SBATCH --gpus-per-node=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=24g
#SBATCH --time=00:59:00
#SBATCH --job-name=ac_accept
#SBATCH --output=logs/slurm-%j.out
set -euo pipefail
cd "${SLURM_SUBMIT_DIR}"
export AGENTCACHE_PORT=$((20000 + SLURM_JOB_ID % 20000))
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
model=$(python3 -c "import json;print(json.load(open('provenance/model.json'))['snapshot_path'])")
exec bash delta/container.sh python3 engine/acceptance.py --model "$model" \
  --out "provenance/agentcache_acceptance_${SLURM_JOB_ID}.json" "$@"
