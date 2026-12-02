#!/usr/bin/env bash
# Copy of multi2.sbatch for the concurrent test: each lane runs aws/run_conc.sh modes.
# multi.sbatch + per-mode lock (sandbox/concurrency/logs/lock_MODE) so two chains can share modes.
# Several experiments in parallel inside one multi-GPU job (interactive QoS = 1 job per user,
# but no per-user GPU cap, so one job with N GPUs runs N lanes at once).
# Usage: sbatch -p gpuH200x8-interactive --gpus-per-node=4 --cpus-per-task=12 --mem=192g \
#          --time=00:59:00 delta/multi.sbatch delta/lanes_h200.txt
# LANEFILE: one line per GPU, read when the job STARTS (so it can be edited while pending).
# Line i = modes run in order on GPU i. A mode stays on one lane (one GPU type per run).
# Exit 75 = out of time, resume by resubmitting (finished modes get sandbox/concurrency/logs/chain_done_MODE).
#SBATCH --account=bjyy-delta-gpu
#SBATCH --nodes=1
#SBATCH --job-name=ac_conc
#SBATCH --output=sandbox/concurrency/logs/slurm-%j.out
set -uo pipefail
cd "${SLURM_SUBMIT_DIR:-.}"
export CONTAINER=delta/container.sh
if end="$(squeue -h -j "${SLURM_JOB_ID:-0}" -o %e 2>/dev/null)" && [[ -n "$end" ]]; then
  export AGENTCACHE_DEADLINE=$(( $(date -d "$end" +%s) - 180 ))
fi
nvidia-smi --query-gpu=index,name,memory.total --format=csv || true
IFS=, read -ra G <<< "${CUDA_VISIBLE_DEVICES:-}"
mapfile -t L < <(grep -v '^[[:space:]]*#' "$1" | sed '/^[[:space:]]*$/d')
echo "$(date '+%F %T') job ${SLURM_JOB_ID:-?} gpus=${CUDA_VISIBLE_DEVICES:-none} lanes=${#L[@]}" >> sandbox/concurrency/logs/multi.log
lane() {
  local i=$1; shift
  local mode r
  for mode in "$@"; do
    [[ -e sandbox/concurrency/logs/chain_done_$mode ]] && continue
    # A mode may be listed in two chains (work stealing): a lock dir held by a live job skips it.
    local lk="sandbox/concurrency/logs/lock_$mode" owner
    if ! mkdir "$lk" 2>/dev/null; then
      owner=$(cat "$lk/job" 2>/dev/null)
      # Held = owner not yet written (being taken) or owner job (this one included) still alive.
      if [[ -z "$owner" ]] || squeue -h -j "$owner" 2>/dev/null | grep -q .; then
        echo "$(date '+%F %T') job ${SLURM_JOB_ID:-?} lane $i $mode held by job $owner; skipped" >> sandbox/concurrency/logs/multi.log; continue
      fi
    fi
    echo "${SLURM_JOB_ID:-0}" > "$lk/job"
    AGENTCACHE_RUN="$mode" CUDA_VISIBLE_DEVICES="${G[$i]}" \
      AGENTCACHE_PORT=$(( 20000 + (${SLURM_JOB_ID:-0} % 2000) * 8 + i )) \
      bash sandbox/concurrency/run_conc.sh "$mode" >> "sandbox/concurrency/logs/multi_lane${i}_$mode.log" 2>&1
    r=$?
    echo "$(date '+%F %T') job ${SLURM_JOB_ID:-?} lane $i gpu ${G[$i]} $mode rc=$r" >> sandbox/concurrency/logs/multi.log
    rm -rf "$lk"
    if [[ $r == 0 ]]; then touch "sandbox/concurrency/logs/chain_done_$mode"
    elif [[ $r == 75 ]]; then return 75
    else  # unattended overnight: a failing mode must not block the rest of its lane; keep the evidence
      echo "$r job ${SLURM_JOB_ID:-?}" > "sandbox/concurrency/logs/chain_failed_$mode"
      touch "sandbox/concurrency/logs/chain_done_$mode"
    fi
  done
}
pids=()
for i in "${!L[@]}"; do
  (( i < ${#G[@]} )) || { echo "lane $i: no GPU left" >> sandbox/concurrency/logs/multi.log; break; }
  # shellcheck disable=SC2086
  lane "$i" ${L[$i]} & pids+=($!)
done
rc=0
for p in "${pids[@]}"; do
  wait "$p"; r=$?
  if [[ $r == 75 ]]; then rc=75; elif [[ $r != 0 && $rc == 0 ]]; then rc=$r; fi
done
exit $rc
