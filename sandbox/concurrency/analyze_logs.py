"""Log-level checks for the confirmatory runs (read-only over runs/conc_f*). Writes results_logs.md.
1. Correctness: identical output_ids per request, policy vs B0 (same family/budget/N/seed), with a B0-vs-B0
   reference (same N, different order seed: same prompts, different batching) for batch nondeterminism.
2. Event overhead: share of each task's wall time spent in lifecycle round trips (client_event_ms), and the
   paper-style per-task speedup excluding those round trips.
3. Per-task speedup = B0 task wall / policy task wall, geometric mean, 95% bootstrap over tasks (10k).
4. Switch TTFT: p50 of TTFT alone vs TTFT + the event round trips the agent waited on just before the switch."""
import hashlib, json, math, random, re, statistics as st, sys
from collections import defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent
POL = ('B0', 'A0', 'B1_branch')
outs = {}                                  # (fam, budget, N, seed, policy) -> {(task, event_id): (prompt_sha, out_hash)}
tasks = defaultdict(dict)                  # (fam, budget, N, seed) -> policy -> {task: (wall_ms, event_ms)}
sw = defaultdict(lambda: defaultdict(lambda: ([], [])))  # (fam, budget, N) -> policy -> (ttft, ttft+wait)
capped = set()
fam_filter = sys.argv[1:] or None
for run in sorted(HERE.glob('runs/conc_f*')):
    m = re.match(r'conc_(fE1e4h200|fE1e4|fE1h200|fE1|frev|fwl|freal)(\d*)_f([a-z0-9]+?)(\d{3})?$', run.name)
    if not m: continue
    fam, tseed, mode, oseed = m.groups()
    if fam_filter and fam not in fam_filter: continue
    seed = tseed or oseed or '100'
    for d in sorted(run.glob('[0-9]*')):
        sp = d / 'status.json'
        if not sp.exists(): continue
        s = json.loads(sp.read_text())
        if s.get('status') != 'ok' or s['policy'] not in POL: continue
        k = (fam, s['budget'], s['concurrency'], seed)
        if s['summary'].get('capped'): capped.add(k)
        o, tw, ev = {}, {}, defaultdict(float)
        for f in d.glob('events_a*.jsonl'):
            wait = 0.0
            for line in open(f):
                r = json.loads(line)
                t = r.get('type')
                if t == 'event':
                    ev[r['task_id']] += r.get('client_event_ms') or 0.0
                    wait += r.get('client_event_ms') or 0.0
                elif t == 'request':
                    if r.get('status') == 'ok':
                        h = hashlib.sha1(json.dumps(r.get('output_ids')).encode()).hexdigest()
                        o[(r['task_id'], r['event_id'])] = (r.get('prompt_sha256'), h)
                        if r.get('is_switch') and r.get('ttft_ms') is not None:
                            a, b = sw[k[:3]][s['policy']]
                            a.append(r['ttft_ms']); b.append(r['ttft_ms'] + wait)
                    wait = 0.0
                elif t == 'trace' and r.get('status') == 'ok':
                    tw[r['task_id']] = r['trace_wall_ms']
        outs[k + (s['policy'],)] = o
        tasks[k][s['policy']] = {t: (w, ev[t]) for t, w in tw.items()}

def same(a, b):
    keys = [x for x in a if x in b and a[x][0] == b[x][0]]
    return (sum(a[x][1] == b[x][1] for x in keys), len(keys))
def boot(xs, n=10000, rng=random.Random(0)):
    lg = [math.log(x) for x in xs]
    g = math.exp(st.mean(lg))
    bs = sorted(math.exp(st.mean(rng.choices(lg, k=len(lg)))) for _ in range(n))
    return f'{g:.3f} [{bs[int(.025*n)]:.3f}, {bs[int(.975*n)-1]:.3f}]'
def p50(x): return f'{st.median(x):.0f}' if x else '-'

groups = sorted({k[:3] for k in tasks}, key=lambda k: (k[0], -k[1], k[2]))
out = ['# Log-level checks (analyze_logs.py). Seeds pooled per (family, budget, N); capped cells excluded.', '',
       '## 1. Correctness: % requests with identical output tokens', '',
       '| family | budget | N | A0 vs B0 | B1_branch vs B0 | B0 vs B0 other seed (reference) | requests compared |',
       '|---|---:|---:|---:|---:|---:|---:|']
for g in groups:
    seeds = sorted({k[3] for k in tasks if k[:3] == g})
    cmp = {x: [0, 0] for x in ('A0', 'B1_branch', 'ref')}
    for sd in seeds:
        b0 = outs.get(g + (sd, 'B0'))
        if not b0: continue
        for x in ('A0', 'B1_branch'):
            if g + (sd, x) in outs:
                a, n = same(outs[g + (sd, x)], b0); cmp[x][0] += a; cmp[x][1] += n
        for sd2 in seeds:
            if sd2 > sd and g + (sd2, 'B0') in outs:
                a, n = same(outs[g + (sd2, 'B0')], b0); cmp['ref'][0] += a; cmp['ref'][1] += n
    pc = lambda v: f'{100*v[0]/v[1]:.1f}%' if v[1] else '-'
    out.append(f'| {g[0]} | {g[1]} | {g[2]} | {pc(cmp["A0"])} | {pc(cmp["B1_branch"])} | {pc(cmp["ref"])} | {cmp["A0"][1]} |')

out += ['', '## 2-3. Per-task speedup vs B0 (geo mean, 95% bootstrap over tasks) and event round-trip share', '',
        '| family | budget | N | tasks | A0 speedup | A0 excl. round trips | B1_branch speedup | A0 event share of task wall | A0 event ms/task |',
        '|---|---:|---:|---:|---|---|---|---:|---:|']
for g in groups:
    sp = {'A0': [], 'A0x': [], 'B1_branch': []}; share, evm = [], []
    for k in tasks:
        if k[:3] != g or k in capped or 'B0' not in tasks[k]: continue
        b0 = tasks[k]['B0']
        for x in ('A0', 'B1_branch'):
            for t, (w, e) in tasks[k].get(x, {}).items():
                if t not in b0: continue
                sp[x].append(b0[t][0] / w)
                if x == 'A0':
                    sp['A0x'].append((b0[t][0] - b0[t][1]) / (w - e)); share.append(e / w); evm.append(e)
    if not sp['A0']: continue
    out.append(f'| {g[0]} | {g[1]} | {g[2]} | {len(sp["A0"])} | {boot(sp["A0"])} | {boot(sp["A0x"])} | '
               f'{boot(sp["B1_branch"]) if sp["B1_branch"] else "-"} | {100*st.mean(share):.1f}% | {st.mean(evm):.0f} |')

out += ['', '## 4. Switch TTFT p50 (ms): TTFT alone / TTFT + event round trips just before the switch', '',
        '| family | budget | N | B0 | A0 | B1_branch |', '|---|---:|---:|---|---|---|']
for g in groups:
    c = sw.get(g, {})
    out.append(f'| {g[0]} | {g[1]} | {g[2]} | ' + ' | '.join(f'{p50(c[x][0])} / {p50(c[x][1])}' if x in c else '-' for x in POL) + ' |')
(HERE / ('results_logs.md' if not fam_filter else 'results_logs_' + '_'.join(fam_filter) + '.md')).write_text('\n'.join(out) + '\n')
print('\n'.join(out))
