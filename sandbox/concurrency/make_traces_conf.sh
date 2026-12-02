#!/usr/bin/env bash
# Confirmatory traces (see CONFIRMATORY.md). Run INSIDE the container from the repo root:
#   CPU_ONLY=1 bash delta/container.sh bash sandbox/concurrency/make_traces_conf.sh
# Seeds 300/301 = the pilot traces (symlinked, unchanged); seed 302 is new. freal = traces/real.json.
set -euo pipefail
cd "$(dirname "$0")/../.."
rev="$(python3 -c 'import json;print(json.load(open("provenance/model.json"))["revision"])')"
tok=Qwen/Qwen2.5-Coder-7B-Instruct
T=sandbox/concurrency/traces
mk() {  # name branching depth payload revisit tasks seed
  [[ -e $T/$1.json ]] && { echo "$T/$1.json exists; kept"; return; }
  python3 -m agentcache make-tree --tokenizer "$tok" --revision "$rev" --tasks "$6" --prefix 2048 --payload "$4" \
    --branching "$2" --depth "$3" --output-tokens 128 --revisit "$5" --seed "$7" --split dev --out "$T/$1.json"
  python3 -m agentcache validate --traces "$T/$1.json" >/dev/null
}
mk revisit3 4 2 2048 0.75 32 302
mk widelong3 6 2 4096 0.75 32 302
cd $T
for p in "frev300 revisit" "frev301 revisit2" "frev302 revisit3" "fwl300 widelong" "fwl301 widelong2" "fwl302 widelong3" "freal real"; do
  set -- $p; [[ -e $1.json ]] || ln -s "$2.json" "$1.json"
done
ls -l f*.json
