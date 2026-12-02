#!/usr/bin/env bash
# Run INSIDE the container (CPU_ONLY=1 bash delta/container.sh bash sandbox/concurrency/make_traces_conc.sh).
# Trace variants for the concurrent test, chosen in sandbox/concurrency/sim/out_variants.txt: 32 tasks, seed 300.
set -euo pipefail
cd "$(dirname "$0")/../.."
rev="$(python3 -c 'import json;print(json.load(open("provenance/model.json"))["revision"])')"
tok=Qwen/Qwen2.5-Coder-7B-Instruct
mkdir -p sandbox/concurrency/traces
mk() {  # name branching depth payload revisit [tasks] [seed]
  [[ -e sandbox/concurrency/traces/$1.json ]] && { echo "sandbox/concurrency/traces/$1.json exists; kept"; return; }
  python3 -m agentcache make-tree --tokenizer "$tok" --revision "$rev" --tasks "${6:-32}" --prefix 2048 --payload "$4" \
    --branching "$2" --depth "$3" --output-tokens 128 --revisit "$5" --seed "${7:-300}" --split dev --out "sandbox/concurrency/traces/$1.json"
  python3 -m agentcache validate --traces "sandbox/concurrency/traces/$1.json" >/dev/null
}
mk base 4 2 2048 0.25
mk revisit 4 2 2048 0.75
mk wide 8 2 2048 0.5
mk long 4 2 6144 0.5
mk widelong 6 2 4096 0.75
# Single-agent (N=1) runs: first 10 tasks of the same variants (per-task seeds, so identical tasks).
mk revisit_t10 4 2 2048 0.75 10
mk long_t10 4 2 6144 0.5 10
mk widelong_t10 6 2 4096 0.75 10
# Second seed of the two most promising variants (timing CIs across seeds).
mk revisit2 4 2 2048 0.75 32 301
mk widelong2 6 2 4096 0.75 32 301
echo 'Traces ready: sandbox/concurrency/traces/*.json'
