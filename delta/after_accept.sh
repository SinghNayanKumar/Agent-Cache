#!/usr/bin/env bash
# Login-node driver (run in tmux): wait for the acceptance job, and only if every case passed
# (provenance/agentcache_patch.txt written) create the A configs and start the paired A chain.
# Usage: tmux new -d -s acA 'bash delta/after_accept.sh JOBID'
set -uo pipefail
cd "$(dirname "$0")/.."
jid="$1"; log=logs/chain_ac.log
say() { echo "$(date '+%F %T') [ac] $*" >> "$log"; }
say "waiting for acceptance job $jid"
while :; do
  s=$(sacct -n -X -P -j "$jid" -o State 2>/dev/null | head -1 | cut -d' ' -f1)
  case "$s" in PENDING|RUNNING|REQUEUED|CONFIGURING|COMPLETING|"") sleep 120 ;; *) break ;; esac
done
say "acceptance job $jid ended: $s"
if [[ ! -s provenance/agentcache_patch.txt ]]; then
  say "acceptance did not pass (no provenance/agentcache_patch.txt): A chain NOT started"; exit 1
fi
say "patch pinned $(cat provenance/agentcache_patch.txt); creating A configs"
CPU_ONLY=1 bash delta/container.sh python3 aws/prepare_final.py >> "$log" 2>&1 || { say "prepare_final failed"; exit 1; }
say "starting chain: ${AC_MODES:=e0_ac e3 e3_sync e3_prio e1_ac e4_ac e1_linear_ac real_dev_ac real_ac e2_ac}"
# RAM: SGLang's HiCache keeps a fixed 10 GiB host reserve on top of the host pool (2x the device cap),
# so the larger E2 points need ~36 GB; the paper-default depth-4 tree at 0.25 (e2_paper_ac) ~40 GB.
# 30 min jobs backfill hours sooner than 59 min ones; cells checkpoint per task, so they still finish.
CHAIN=ac2 TIME="${TIME:-00:30:00}" MEM_GB="${MEM_GB:-48}" PARTITION="${PARTITION:-gpuA40x4-interactive}" bash delta/chain.sh $AC_MODES
# B_max runs also go here (calibrate_ac measures this GPU): at 100 % B_max the HiCache host pool
# (2x the device cap) plus SGLang's 10 GiB reserve needs ~55 GB, more than the 48 GB above.
# The 4x4 tree's tasks are the longest (~25-40 min each on an A40): run them on the faster A100s
# (free once the int chain is done); cells checkpoint per task, so 1 h jobs suffice.
CHAIN=ac3 MEM_GB=64 TIME="${LATE_TIME:-00:59:00}" PARTITION="${LATE_PARTITION:-gpuA100x4-interactive}" exec bash delta/chain.sh ${AC_LATE_MODES:-e2_paper_ac calibrate_ac e1_bmax_ac}
