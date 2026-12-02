#!/usr/bin/env bash
# Fallback for the H200 queue (CONFIRMATORY.md v3): at 22:00 CST 29/11, if no widelong run has started on the
# H200, move the WHOLE widelong family to the A100 lanes (one GPU type per family is kept). Logs to logs/fallback.log.
set -uo pipefail
cd "$(dirname "$0")"
until (( $(date +%s) >= $(date -d '2026-11-29 22:00' +%s) )); do sleep 300; done
if ls -d runs/conc_fwl* >/dev/null 2>&1; then echo "$(date '+%F %T') widelong already started on H200; nothing moved" >> logs/fallback.log; exit 0; fi
WL="conc_fwl300_fbwl conc_fwl301_fbwl conc_fwl302_fbwl conc_fwl300_fsat conc_fwl301_fsat conc_fwl302_fsat"
for f in lanes_conf_a.txt lanes_conf_b.txt lanes_conf_3.txt lanes_conf_4.txt lanes_conf_5.txt lanes_conf_6.txt; do
  { grep '^#' "$f"; echo "$(grep -v '^#' "$f") $WL"; } > "$f.new" && mv "$f.new" "$f"
done
{ echo '# H200 after fallback: widelong moved to A100; only the fE1 hardware replica is left here.'
  echo 'conc_fE1h200_fe1b100 conc_fE1h200_fe1q100 conc_fE1h200_fe1b101 conc_fE1h200_fe1q101 conc_fE1h200_fe1b102 conc_fE1h200_fe1q102'; } > lanes_conf_h200.txt.new && mv lanes_conf_h200.txt.new lanes_conf_h200.txt
echo "$(date '+%F %T') H200 not started: widelong family moved to the A100 lanes" >> logs/fallback.log
