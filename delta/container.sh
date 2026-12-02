#!/usr/bin/env bash
# Delta equivalent of aws/container.sh: run a command inside the pinned SGLang image.
# GPU is exposed with --nv only inside a Slurm GPU allocation (or when CPU_ONLY!=1).
set -euo pipefail
cd "$(dirname "$0")/.."
W="${AGENTCACHE_WORK:-/work/nvme/bjyy/$USER}"
sif="${AGENTCACHE_SIF:-$W/images/sglang-v0.5.23-cu130.sif}"
[[ -f "$sif" ]] || { echo "Missing image $sif" >&2; exit 1; }
args=(--nv)
if [[ "${CPU_ONLY:-0}" == 1 ]]; then args=(); fi
mkdir -p "$W/cache"
# --cleanenv drops Slurm's GPU binding; pass it through explicitly when set.
if [[ -n "${CUDA_VISIBLE_DEVICES:-}" ]]; then args+=(--env "CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES"); fi
exec apptainer exec "${args[@]}" --cleanenv --bind "$W:$W" --pwd "$PWD" \
  --env HOME="$W/cache",HF_HOME="$W/hf",HF_HUB_CACHE="$W/hf",HF_HUB_OFFLINE=1,XDG_CACHE_HOME="$W/cache" \
  --env TRITON_CACHE_DIR="$W/cache/triton",TORCHINDUCTOR_CACHE_DIR="$W/cache/torch" \
  --env AGENTCACHE_PORT="${AGENTCACHE_PORT:-}",AGENTCACHE_DRYRUN="${AGENTCACHE_DRYRUN:-}",SLURM_JOB_ID="${SLURM_JOB_ID:-}" \
  "$sif" "$@"
