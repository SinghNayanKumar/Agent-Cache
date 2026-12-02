"""Remaining preregistered metrics (CONFIRMATORY.md): req/s, switch TTFT p95, latency p50, evicted tokens,
tasks finished, and A0's reclaimed tokens. Read-only over runs/conc_f*; writes results_extra.md."""
import json, re, statistics as st
from collections import defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent
POL = ('B0', 'B1_branch', 'A0')
g = defaultdict(lambda: defaultdict(list))   # (fam, budget, N) -> policy -> [dict]
for run in sorted(HERE.glob('runs/conc_f*')):
    m = re.match(r'conc_(fE1e4h200|fE1e4|fE1h200|fE1|frev|fwl|freal)(\d*)_f([a-z0-9]+?)(\d{3})?$', run.name)
    if not m: continue
    for d in run.glob('[0-9]*'):
        p = d / 'status.json'
        if not p.exists(): continue
        s = json.loads(p.read_text())
        if s.get('status') != 'ok' or s['policy'] not in POL: continue
        x = dict(s['summary'])
        if s['policy'] == 'A0':
            rec = 0
            for f in d.glob('events_a*.jsonl'):
                last = None
                for line in open(f):
                    if '"type": "trace"' in line: last = line
                if last:
                    c = (json.loads(last).get('agentcache_stats') or {}).get('counters') or {}
                    rec = max(rec, c.get('abandon_reclaimed_tokens', 0))
            x['reclaimed'] = rec
        g[(m.group(1), s['budget'], s['concurrency'])][s['policy']].append(x)
def mean(xs, k, f='{:.2f}'):
    v = [x[k] for x in xs if x.get(k) is not None]
    return f.format(st.mean(v)) if v else '-'
out = ['# Remaining preregistered metrics (mean over seeds; B0 / B1_branch / A0)', '',
       '| family | budget | N | seeds | req/s | switch TTFT p95 ms | latency p50 ms | evicted tokens (k) | tasks done / total | A0 reclaimed / prompt tokens |',
       '|---|---:|---:|---:|---|---|---|---|---|---:|']
for key in sorted(g, key=lambda k: (k[0], -k[1], k[2])):
    c = g[key]
    if not all(p in c for p in POL): continue
    row = lambda k, f='{:.2f}': ' / '.join(mean(c[p], k, f) for p in POL)
    ev = ' / '.join(mean([{**x, 'e': x['evicted_tokens'] / 1e3} for x in c[p] if 'evicted_tokens' in x], 'e', '{:.0f}') for p in POL)
    done = ' / '.join(f"{sum(x['tasks_done'] for x in c[p])}" for p in POL) + f" of {sum(x['tasks_total'] for x in c['B0'])}"
    a = c['A0']; rec = st.mean(x['reclaimed'] / x['prompt_tokens'] for x in a)
    out.append(f"| {key[0]} | {key[1]} | {key[2]} | {min(len(c[p]) for p in POL)} | {row('throughput_req_s')} | {row('switch_ttft_p95_ms', '{:.0f}')} | "
               f"{row('latency_p50_ms', '{:.0f}')} | {ev} | {done} | {rec:.2f} |")
(HERE / 'results_extra.md').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
