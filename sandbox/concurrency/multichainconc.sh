#!/usr/bin/env bash
# Login-node driver for sandbox/concurrency/multiconc.sbatch (concurrent test). Progress = finished cells (status ok).
# LANEFILE has sandbox/concurrency/logs/chain_done_MODE (or a job fails twice without progress).
# Usage (tmux): PARTITION=gpuH200x8-interactive GPUS=4 bash delta/multichain.sh delta/lanes_h200.txt
set -uo pipefail
cd "$(dirname "$0")/../.."
mkdir -p sandbox/concurrency/logs sandbox/concurrency/runs
LF="$1"; P="${PARTITION:-gpuH200x8-interactive}"; NG="${GPUS:-4}"; T="${TIME:-00:59:00}"
MEM="${MEM_GB:-$((NG*48))}"; # Free GPUs are often stranded on CPU-full nodes: ask few CPUs per GPU.
CPN="${CPUS_PER_GPU:-3}"; CH="${CHAIN:-multi}"; log="sandbox/concurrency/logs/chain_$CH.log"
say() { echo "$(date '+%F %T') [$CH] $*" >> "$log"; }
modes() { grep -v '^[[:space:]]*#' "$LF" | tr ' ' '\n' | sed '/^[[:space:]]*$/d'; }
left() { local n=0 m; for m in $(modes); do [[ -e sandbox/concurrency/logs/chain_done_$m ]] || n=$((n+1)); done; echo $n; }
prog() { echo $(( $(grep -l '"status": "ok"' sandbox/concurrency/runs/*/[0-9]*/status.json 2>/dev/null | wc -l) + $(cat sandbox/concurrency/runs/*/[0-9]*/tasks_done.jsonl 2>/dev/null | wc -l) )); }
stalls=0
while (( $(left) > 0 )); do
  before=$(prog)
  if ! jid=$(sbatch --parsable -p "$P" --gpus-per-node="$NG" --cpus-per-task=$((NG*CPN)) --mem="${MEM}g" \
               --time="$T" sandbox/concurrency/multiconc.sbatch "$LF" 2>>"$log"); then
    say "sbatch refused; retry in 5 min"; sleep 300; continue
  fi
  say "job $jid ($NG GPU, ${MEM}G, modes left $(left))"
  while :; do
    s=$(sacct -n -X -P -j "$jid" -o State 2>/dev/null | head -1 | cut -d' ' -f1)
    case "$s" in PENDING|RUNNING|REQUEUED|RESIZING|SUSPENDED|CONFIGURING|COMPLETING|"") sleep 60 ;; *) break ;; esac
  done
  code=$(sacct -n -X -P -j "$jid" -o ExitCode | head -1 | cut -d: -f1)
  after=$(prog); say "job $jid ended state=$s exit=$code tasks $before->$after, modes left $(left)"
  if (( after > before )); then stalls=0; else stalls=$((stalls+1)); fi
  (( stalls >= 2 )) && { say "no progress in 2 jobs: stopped"; exit 1; }
done
say "all lanes done"
