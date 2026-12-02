#!/usr/bin/env bash
# Usage: sbatch --time=HH:MM:SS delta/job.sbatch MODE   (MODE as in aws/run.sh)
# Exit 75 = out of time, resume with the same AGENTCACHE_RUN (delta/chain.sh does this).
#SBATCH --account=bjyy-delta-gpu
#SBATCH --partition=gpuA40x4
#SBATCH --nodes=1
#SBATCH --gpus-per-node=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=40g
#SBATCH --job-name=agentcache
#SBATCH --output=logs/slurm-%j.out
set -euo pipefail
cd "${SLURM_SUBMIT_DIR}"
# A40 nodes are shared by up to 4 jobs: derive a private server port from the job id.
export AGENTCACHE_PORT=$((20000 + SLURM_JOB_ID % 20000))
export CONTAINER=delta/container.sh
# Stop starting new cells 3 min before the Slurm time limit; the chain resumes the run.
end="$(squeue -h -j "$SLURM_JOB_ID" -o %e)"
export AGENTCACHE_DEADLINE=$(( $(date -d "$end" +%s) - 180 ))
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
exec bash aws/run.sh "$1"
