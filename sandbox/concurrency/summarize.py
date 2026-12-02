"""Partial-results table for the sandbox runs (read-only over sandbox/concurrency/runs).
Writes sandbox/concurrency/results_partial.md. Run from anywhere: python3 summarize.py
R/P = recomputed / prompt tokens over finished requests; thr = requests/s over the cell makespan;
capped = the cell hit its wall-clock cap (policies compared on what they finished in the same time)."""
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
rows = []
for d in sorted(HERE.glob('runs/*/[0-9]*')):
    if 'superseded' in str(d) or '_interrupted' in str(d):
        continue
    st = json.loads((d / 'status.json').read_text()) if (d / 'status.json').exists() else {}
    P = R = n = 0
    lat = 0.0
    for f in d.glob('events*.jsonl'):
        for line in f.read_text().splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get('type') == 'request' and r.get('status') == 'ok':
                P += r['prompt_tokens']; R += r['prompt_tokens'] - (r.get('cached_tokens') or 0)
                n += 1; lat += r['latency_ms']
    s = st.get('summary', {})
    rows.append((d.parent.name, st.get('policy', d.name.split('_')[1]), st.get('budget'), st.get('concurrency', 1),
                 st.get('status', '?'), n, f'{R/P:.3f}' if P else '-',
                 f"{s['throughput_req_s']:.3f}" if s.get('throughput_req_s') else '-',
                 f'{lat/n/1000:.2f}' if n else '-',
                 f"{s['ttft_p50_ms']:.0f}" if s.get('ttft_p50_ms') else '-',
                 'yes' if s.get('capped') else '', f"{s.get('tasks_done')}/{s.get('tasks_total')}" if 'tasks_done' in s else '',
                 st.get('duration_s') or (round(s['makespan_s']) if s.get('makespan_s') else '')))
out = [f'# Sandbox partial results ({time.strftime("%Y-%m-%d %H:%M %Z")})', '',
       '| run | policy | budget | N | status | req | R/P | thr req/s | mean lat s | TTFT p50 ms | capped | tasks | wall s |',
       '|---|---|---:|---:|---|---:|---:|---:|---:|---:|---|---|---:|']
out += ['| ' + ' | '.join(str(x) for x in r) + ' |' for r in sorted(rows, key=lambda r: (r[0], r[2] or 0, r[3], r[1]))]
done = [p.name[len('chain_done_'):] for p in (HERE / 'logs').glob('chain_done_*')]
failed = [p.name[len('chain_failed_'):] for p in (HERE / 'logs').glob('chain_failed_*')]
out += ['', f'Modes done: {", ".join(sorted(done)) or "none"}', f'Modes failed: {", ".join(sorted(failed)) or "none"}']
(HERE / 'results_partial.md').write_text('\n'.join(out) + '\n')
print(f'{len(rows)} cells -> {HERE / "results_partial.md"}')
