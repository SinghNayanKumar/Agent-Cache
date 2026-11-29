#!/usr/bin/env bash
# 28/11: summarize every complete delta run into analysis/v3 (v2 = 27/11 subset, kept).
cd /work/nvme/bjyy/sgiovanetti/Agent-Cache
for d in runs/delta_*; do case $d in *superseded*) continue;; esac
  n=$(basename $d); [[ -e $d/complete.json && ! -e analysis/v3/$n/summary.csv ]] || continue
  CPU_ONLY=1 nice bash delta/container.sh python3 -m agentcache summarize --runs $d --out analysis/v3/$n > analysis/v3/$n.log 2>&1 && echo "ok $n" || echo "FAIL $n"
done
echo DONE
