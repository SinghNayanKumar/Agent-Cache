#!/usr/bin/env bash
# Login-node driver for Delta. Interactive GPU partitions start soonest but allow one job
# per user and 1 h per job; batch queues wait days near deadlines. So: submit one job per
# mode, resume the same run (fixed AGENTCACHE_RUN) until it completes, then the next mode.
# Usage (inside tmux on a login node, so it survives logout and a closed laptop):
#   tmux new -d -s ac 'CHAIN=int PARTITION=gpuA100x4-interactive bash delta/chain.sh final_pilot calibrate e0 e1'
# Env: CHAIN (name: logs/chain_$CHAIN.log), PARTITION, TIME, MEM_GB (start RAM; +8 GB after an
# out-of-memory kill), WAIT_FOR (mode whose done marker must exist first, e.g. final_pilot).
# Markers: logs/chain_{done,failed}_MODE (shared, so chains can wait on each other).
set -uo pipefail
cd "$(dirname "$0")/.."
CHAIN="${CHAIN:-main}"; P="${PARTITION:-gpuA100x4-interactive}"; T="${TIME:-00:59:00}"
# Small RAM requests backfill much sooner: nodes with a free GPU often have ~11 GB RAM left.
MEM="${MEM_GB:-11}"
mkdir -p logs; log="logs/chain_$CHAIN.log"
echo $$ > "logs/chain_$CHAIN.pid"
say() { echo "$(date '+%F %T') [$CHAIN] $*" >> "$log"; }
state_of() { sacct -n -X -P -j "$1" -o State 2>/dev/null | head -1 | cut -d' ' -f1; }
# Progress = finished cells + finished tasks (long cells checkpoint per task, see runner.run).
ok_cells() { echo $(( $(grep -l '"status": "ok"' runs/"$1"/[0-9]*/status.json runs/"$1"_*/[0-9]*/status.json 2>/dev/null | wc -l)
                   + $(cat runs/"$1"/[0-9]*/tasks_done.jsonl runs/"$1"_*/[0-9]*/tasks_done.jsonl 2>/dev/null | wc -l) )); }
if [[ -n "${WAIT_FOR:-}" ]]; then
  say "waiting for $WAIT_FOR"
  until [[ -e "logs/chain_done_$WAIT_FOR" ]]; do
    [[ -e "logs/chain_failed_$WAIT_FOR" ]] && { say "$WAIT_FOR failed: not starting"; exit 1; }
    sleep 120
  done
fi
for mode in "$@"; do
  if [[ -e logs/chain_done_$mode ]]; then say "skip $mode (done)"; continue; fi
  name="delta_$mode"; fails=0; stalls=0; n=0
  while true; do
    n=$((n+1)); before=$(ok_cells "$name")
    if ! jid=$(sbatch --parsable -p "$P" --time="$T" --mem="${MEM}g" --job-name="ac_$mode" \
                 --export=ALL,AGENTCACHE_RUN="$name" delta/job.sbatch "$mode" 2>>"$log"); then
      say "sbatch refused; retry in 5 min"; sleep 300; continue
    fi
    say "$mode: job $jid (attempt $n, ${MEM}G, finished cells so far $before)"
    # Wait for a terminal state; tolerate transient Slurm query failures.
    while :; do
      s=$(state_of "$jid")
      case "$s" in PENDING|RUNNING|REQUEUED|RESIZING|SUSPENDED|CONFIGURING|COMPLETING|"") sleep 60 ;; *) break ;; esac
    done
    code=$(sacct -n -X -P -j "$jid" -o ExitCode | head -1 | cut -d: -f1)
    after=$(ok_cells "$name")
    say "$mode: job $jid ended state=$s exit=$code cells $before->$after"
    if [[ "$s" == COMPLETED && "$code" == 0 ]]; then touch "logs/chain_done_$mode"; break; fi
    if [[ "$s" == OUT_OF_MEMORY ]] && (( MEM < 64 )); then
      MEM=$((MEM+8)); say "$mode: out of memory, retry with ${MEM}G"; continue
    fi
    if [[ "$code" == 75 || "$s" == TIMEOUT || "$s" == PREEMPTED || "$s" == NODE_FAIL ]]; then
      # Out of time is fine while cells keep finishing; a cell that never fits in one job is a failure.
      if (( after > before )); then stalls=0; else stalls=$((stalls+1)); fi
      if (( stalls < 2 )); then continue; fi
      say "$mode: no progress in 2 jobs"
    fi
    fails=$((fails+1))
    if [[ "$mode" == final_pilot ]]; then say "pilot failed: chain stopped"; touch logs/chain_failed_final_pilot; exit 1; fi
    if (( fails >= 2 )); then say "$mode FAILED; moving on"; touch "logs/chain_failed_$mode"; break; fi
  done
done
say "chain finished"
