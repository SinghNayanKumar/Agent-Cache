"""Why A0 fails past saturation (stress tree, B_max, N=32). Read-only over runs/conc_fwl*; writes results_overfree.md.
1. Progress inside the 1,080 s cap: requests and tasks finished, R/P, switch-request cache hit ratio.
2. Over-freeing: each abandon's reclaimed tokens vs the SAME event (task, event id) in the N=4 cell of the same
   trace seed, where nothing is evicted. More tokens than the reference = state that open branches still shared."""
import glob, json, statistics as st
from pathlib import Path
HERE = Path(__file__).resolve().parent
def cell(seed, mode, pol, n):
    return glob.glob(str(HERE / f'runs/conc_fwl{seed}_{mode}/0*_{pol}_316167_n{n}'))[0]
def scan(d):
    req, ab, tasks, sw = [], {}, 0, []
    for f in glob.glob(d + '/events_a*.jsonl'):
        for line in open(f):
            r = json.loads(line)
            if r['type'] == 'request' and r.get('status') == 'ok':
                req.append(r)
                if r['is_switch']: sw.append(r['cached_tokens'] / r['prompt_tokens'])
            elif r['type'] == 'event' and r['op'] == 'abandon':
                ab[(r['task_id'], r['event_id'])] = (r.get('response') or {}).get('reclaimed_tokens', 0)
            elif r['type'] == 'trace' and r.get('status') == 'ok': tasks += 1
    P = sum(r['prompt_tokens'] for r in req); C = sum(r['cached_tokens'] for r in req)
    return dict(req=len(req), tasks=tasks, rp=1 - C / P, hit=st.mean(sw), ab=ab)
out = ['# A0 past saturation (analyze_overfree.py): stress tree, B_max, A100', '',
       '## 1. Progress within the 1,080 s cap (N=32)', '',
       '| trace seed | policy | requests done | tasks done | R/P | switch hit ratio |', '|---|---|---:|---:|---:|---:|']
full = {}
for seed in ('300', '301', '302'):
    full[seed] = scan(cell(seed, 'fbwl', 'A0', 4))
    for pol in ('B0', 'B1_branch', 'A0'):
        s = scan(cell(seed, 'fsat', pol, 32))
        out.append(f"| {seed} | {pol} | {s['req']} of {full[seed]['req']} | {s['tasks']} of 32 | {s['rp']:.3f} | {s['hit']:.3f} |")
out += ['', '## 2. Tokens reclaimed by A0 abandon events vs the same events at N=4', '',
        '| trace seed | N | abandons compared | reclaimed at N=4 | reclaimed here | ratio | events freeing > reference (+256 tok) | extra tokens |',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
for seed in ('300', '301', '302'):
    ref = full[seed]['ab']
    for mode, n in (('fbwl', 8), ('fbwl', 16), ('fsat', 32)):
        cur = scan(cell(seed, mode, 'A0', n))['ab']
        ks = [k for k in cur if k in ref]
        a, b = sum(ref[k] for k in ks), sum(cur[k] for k in ks)
        over = sum(cur[k] > ref[k] + 256 for k in ks)
        out.append(f"| {seed} | {n} | {len(ks)} | {a} | {b} | {b/a:.2f} | {over} ({100*over/len(ks):.0f}%) | {sum(max(0, cur[k]-ref[k]) for k in ks)} |")
(HERE / 'results_overfree.md').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
