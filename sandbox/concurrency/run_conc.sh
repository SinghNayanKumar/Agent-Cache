#!/usr/bin/env bash
# Sandbox runs, from the repo root. Writes only under sandbox/concurrency/ (runs, logs). Exit 75 = out of time; resubmit.
#  conc_<variant>_<bmax|q>  N agents share one server (run_concurrent.py; config conc_<variant>_<b>.json or conc_<b>.json)
#  single_<variant>         one agent, cache reset per task (main runner, read-only; config single.json,
#                           traces <variant>_t10.json, budgets 25/50% of the variant's working set)
set -euo pipefail
cd "$(dirname "$0")/../.."
C="${CONTAINER:-aws/container.sh}"
SB=sandbox/concurrency
mode="$1"
mkdir -p $SB/logs $SB/runs
run="${AGENTCACHE_RUN:-$mode}"
extra=()
if [[ -n "${AGENTCACHE_DEADLINE:-}" ]]; then extra+=(--deadline "$AGENTCACHE_DEADLINE"); fi
if [[ "$mode" == single_* ]]; then
  variant="${mode#single_}"; cfg=$SB/configs/single.json; tr=$SB/traces/${variant}_t10.json
  [[ -f "$tr" ]] || { echo "Bad mode $mode" >&2; exit 2; }
  cmd=(python3 -m agentcache run --config "$cfg" --traces "$tr" --out "$SB/runs/$run" --resume)
else
  rest="${mode#conc_}"; variant="${rest%_*}"; budget="${rest##*_}"
  cfg="$SB/configs/conc_${variant}_$budget.json"; [[ -f "$cfg" ]] || cfg="$SB/configs/conc_$budget.json"
  [[ -f "$cfg" && -f "$SB/traces/$variant.json" ]] || { echo "Bad mode $mode" >&2; exit 2; }
  cmd=(python3 $SB/run_concurrent.py --config "$cfg" --traces "$SB/traces/$variant.json" --out "$SB/runs/$run")
fi
set +e
bash "$C" "${cmd[@]}" "${extra[@]}" 2>&1 | tee -a "$SB/logs/$run.log"
exit "${PIPESTATUS[0]}"
