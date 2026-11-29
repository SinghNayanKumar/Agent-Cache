#!/usr/bin/env bash
# Run INSIDE the container (AWS: after aws/prepare.py; Delta: after the model download). Writes E1/E2 manifests and the E4 perturbation.
set -euo pipefail
cd "$(dirname "$0")/.."
rev="$(python3 -c 'import json;print(json.load(open("provenance/model.json"))["revision"])')"
tok=Qwen/Qwen2.5-Coder-7B-Instruct
[[ -e traces/e2 ]] && { echo 'traces/e2 exists; inspect it instead of overwriting' >&2; exit 1; }
# Pilot: tiny tree for the HiCache/B3 smoke test (final_pilot).
python3 -m agentcache make-tree --tokenizer "$tok" --revision "$rev" --tasks 2 --prefix 1024 --payload 512 \
  --branching 2 --depth 2 --output-tokens 32 --revisit 0.5 --split dev --out traces/final_pilot.json
# E2 sweep (also contains the E1 base tree and the linear negative control).
python3 -m agentcache make-sweep --spec configs/e2_sweep.json --out-dir traces/e2 --tokenizer "$tok" --revision "$rev"
# E1 uses the sweep's base point; a copy keeps the E1 path stable.
cp -n traces/e2/base.json traces/final_tree.json
cp -n traces/e2/linear_control.json traces/final_linear.json
# E4: half of the close events withheld until task end, a quarter of the rest delayed 8 events.
python3 -m agentcache perturb --traces traces/final_tree.json --out traces/final_tree_e4.json \
  --drop 0.5 --delay 0.25 --lag 8 --seed 7
for f in traces/final_tree.json traces/final_tree_e4.json; do python3 -m agentcache validate --traces "$f" >/dev/null; done
echo 'Traces ready: traces/e2/*.json, traces/final_tree.json, traces/final_linear.json, traces/final_tree_e4.json'
