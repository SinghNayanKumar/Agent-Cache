#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Container wrapper: Docker on AWS (default), Apptainer on Delta (delta/container.sh).
C="${CONTAINER:-aws/container.sh}"
mode="${1:-pilot}"
case "$mode" in
 pilot) config=aws_pilot; traces=aws_pilot ;;
 baselines) config=aws_baselines; traces=aws_branching ;;
 reference) config=aws_reference; traces=aws_branching ;;
 linear) config=aws_baselines; traces=aws_linear ;;
 # Final protocol (configs from aws/prepare_final.py, traces from aws/make_traces_final.sh).
 final_pilot) config=aws_final_pilot; traces=final_pilot ;;
 calibrate) config=aws_final_calibrate; traces= ;;
 e0) config=aws_final_e0; traces=final_tree ;;
 e1) config=aws_final_e1; traces=final_tree ;;
 e1_linear) config=aws_final_e1_linear; traces=final_linear ;;
 e2) config=aws_final_e2; traces=e2 ;;
 e3) config=aws_final_e3; traces=final_tree ;;
 e3_sync) config=aws_final_e3_sync; traces=final_tree ;;
 e4) config=aws_final_e4; traces=final_tree_e4 ;;
 # Paired AgentCache runs (A0/A1 with baselines on the same plugin engine build).
 e0_ac) config=aws_final_e0_ac; traces=final_tree ;;
 e1_ac) config=aws_final_e1_ac; traces=final_tree ;;
 e1_linear_ac) config=aws_final_e1_linear_ac; traces=final_linear ;;
 e2_ac) config=aws_final_e2_ac; traces=e2 ;;
 # Same runs as e2_ac, sweep points taken from the end on a second GPU (see the claim files below).
 e2_ac_tail) config=aws_final_e2_ac; traces=e2 ;;
 e4_ac) config=aws_final_e4_ac; traces=final_tree_e4 ;;
 real_dev_ac) config=aws_final_real_dev_ac; traces=real_lite_dev ;;
 real_ac) config=aws_final_real_ac; traces=real_lite_eval ;;
 e2_paper_ac) config=aws_final_e2_paper_ac; traces= ;;
 e3_prio) config=aws_final_e3_prio; traces=final_tree ;;
 calibrate_ac) config=aws_final_calibrate; traces= ;;
 e1_bmax_ac) config=aws_final_e1_bmax_ac; traces=final_tree ;;
 # Table 1's B1/B3 at the paper's B_max budgets on the paired engine build, one GPU each.
 e1_bmax_b1_ac) config=aws_final_e1_bmax_b1_ac; traces=final_tree ;;
 e1_bmax_b3_ac) config=aws_final_e1_bmax_b3_ac; traces=final_tree ;;
 # e3 split by policy so its two halves run on two GPUs (same cells as e3, same GPU model).
 e3_a0) config=aws_final_e3_a0; traces=final_tree ;;
 e3_a1) config=aws_final_e3_a1; traces=final_tree ;;
 *) echo 'Choose pilot, baselines, reference, linear, final_pilot, calibrate, e0, e1, e1_linear, e2, e3, e3_sync, e4 or e0_ac, e1_ac, e1_linear_ac, e2_ac, e4_ac, real_dev_ac, real_ac, e2_paper_ac, e3_prio, calibrate_ac, e1_bmax_ac, e1_bmax_b1_ac, e1_bmax_b3_ac, e3_a0, e3_a1' >&2; exit 2 ;;
esac
[[ -f "configs/$config.json" ]] || { echo "Missing configs/$config.json (run aws/prepare_final.py)" >&2; exit 1; }
mkdir -p logs runs analysis
# Lock covers all modes. Never share the GPU with another experiment.
# On Delta every Slurm job owns its own GPU, so jobs may run in parallel.
if [[ "$C" == aws/container.sh ]]; then
 exec 9>logs/gpu.lock
 flock -n 9 || { echo 'Another experiment holds the GPU lock'; exit 1; }
fi
if [[ "$mode" == pilot ]]; then rm -f provenance/pilot.ok; fi
# AGENTCACHE_RUN fixes the run name so a later job can resume it (delta/chain.sh).
run="${AGENTCACHE_RUN:-aws_${mode}_$(date -u +%Y%m%dT%H%M%SZ)_$$}"
[[ "$mode" == e2_ac_tail ]] && run="${run%_tail}"   # writes the e2_ac runs
start=$SECONDS
extra=(--resume)
if [[ -n "${AGENTCACHE_DEADLINE:-}" ]]; then extra+=(--deadline "$AGENTCACHE_DEADLINE"); fi
one() {  # $1 = manifest path, $2 = run name; returns 0 done, 75 out of time, else error
 set +e
 bash "$C" python3 -m agentcache run --config "configs/$config.json" \
  --traces "$1" --out "runs/$2" "${extra[@]}" 2>&1 | tee -a "logs/$2.log"
 local r=${PIPESTATUS[0]}
 set -e
 if [[ $r == 0 && -f "runs/$2/complete.json" && ! -e "analysis/$2" ]]; then
  CPU_ONLY=1 bash "$C" python3 -m agentcache summarize --runs "runs/$2" --out "analysis/$2" || r=1
 fi
 return "$r"
}
rc=0
if [[ "$mode" == calibrate || "$mode" == calibrate_ac ]]; then
 # calibrate_ac measures B_max on the A chain's own GPU (e1_bmax_ac uses it).
 bf=provenance/bmax.json; [[ "$mode" == calibrate_ac ]] && bf=provenance/bmax_ac.json
 if [[ -e $bf ]]; then echo "$bf exists; kept"; exit 0; fi
 bash "$C" python3 -m agentcache calibrate --config "configs/$config.json" \
  --out $bf 2>&1 | tee "logs/$run.log" || rc=1
elif [[ "$mode" == e2 || "$mode" == e2_ac || "$mode" == e2_ac_tail || "$mode" == e2_paper_ac ]]; then
 # One run per sweep manifest; a failed point does not hide the others.
 # e2_paper_ac: the paper's own points that the main sweep cannot afford (traces/e2_paper).
 # e2_ac / e2_ac_tail split the sweep between two GPUs from opposite ends: a point is claimed
 # (logs/claim_<run>) by the first mode that starts it, so every point stays on one GPU type.
 dir=traces/e2; [[ "$mode" == e2_paper_ac ]] && dir=traces/e2_paper
 pts=$(ls $dir/*.json); [[ "$mode" == e2_ac_tail ]] && pts=$(ls $dir/*.json | sort -r)
 for m in $pts; do
  [[ "$(basename "$m")" == index.json ]] && continue
  p="${run}_$(basename "$m" .json)"
  if [[ "$mode" == e2_ac || "$mode" == e2_ac_tail ]]; then
   lk="logs/claim_$p"
   ( set -C; echo "$mode" > "$lk" ) 2>/dev/null || true
   if [[ "$(cat "$lk")" != "$mode" ]]; then echo "$p claimed by $(cat "$lk"); skipped"; continue; fi
  fi
  set +e; one "$m" "$p"; r=$?; set -e
  if [[ $r == 75 ]]; then rc=75; break; fi
  [[ $r == 0 ]] || rc=1
 done
else
 # Paper protocol: three seeds per configuration. When seeded copies exist and the config has
 # repeats > 1, repeat r replays seed r (seed 100 = the original manifest, then 101, 102).
 tr="traces/$traces.json"
 reps="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["repeats"])' "configs/$config.json")"
 if [[ "$reps" == 3 && -e "traces/seeds/${traces}_s101.json" && -e "traces/seeds/${traces}_s102.json" ]]; then
  tr="$tr,traces/seeds/${traces}_s101.json,traces/seeds/${traces}_s102.json"
 fi
 set +e; one "$tr" "$run"; rc=$?; set -e
fi
if [[ ( "$mode" == e0 || "$mode" == e0_ac ) && $rc == 0 && ! -e "analysis/${run}_e0/verdict.json" ]]; then
 CPU_ONLY=1 bash "$C" python3 aws/check_e0.py "runs/$run" || rc=1
fi
printf '%s\n' "$((SECONDS-start))" >> "logs/$run.elapsed_seconds"
if [[ $rc == 0 && "$mode" == pilot ]]; then
 sha256sum provenance/image.txt configs/aws_pilot.json traces/aws_pilot.json > provenance/pilot.ok
fi
exit "$rc"
