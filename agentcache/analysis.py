import csv
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path

from .traces import digest

HICACHE_POLICIES = {'B2', 'B3', 'A1'}

def tier_ratios(policy, ok):
    """HG/P, HC/P, R/P over completed requests; None when any input is unknown."""
    prompt = sum(r['prompt_tokens'] for r in ok)
    if not ok or not prompt:
        return {'HG_over_P': None, 'HC_over_P': None, 'R_over_P': None}
    dev = host = 0
    for r in ok:
        d, h = r.get('cached_device_tokens'), r.get('cached_host_tokens')
        if d is None and r.get('cached_tokens') == 0:
            d, h = 0, 0  # SGLang omits cached_tokens_details when nothing was reused
        elif d is None and policy not in HICACHE_POLICIES and type(r.get('cached_tokens')) is int:
            d, h = r['cached_tokens'], 0  # no host tier: every native hit is a device hit
        if d is None or h is None:
            dev = host = None
            break
        dev += d; host += h
    cached = [r.get('cached_tokens') for r in ok]
    rec = sum(r['prompt_tokens'] - c for r, c in zip(ok, cached)) if all(type(c) is int for c in cached) else None
    return {'HG_over_P': None if dev is None else dev/prompt, 'HC_over_P': None if host is None else host/prompt,
            'R_over_P': None if rec is None else rec/prompt}

PEAK_METRICS = ('sglang:full_token_usage', 'sglang:token_usage', 'sglang:num_used_tokens',
                'sglang:hicache_host_used_tokens', 'sglang:evicted_tokens_total',
                'sglang:hicache_backup_bytes_total')

def memory_profile(root):
    """Peak memory and engine gauges per (policy, budget), maximum over repeats."""
    cols = defaultdict(lambda: defaultdict(list))
    for f in Path(root).glob('*/memory.jsonl'):
        s = json.loads((f.parent/'status.json').read_text())
        rows = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        getters = {'gpu_mem_used_mib': lambda r: r.get('gpu_mem_used_mib'),
                   'server_rss_mib': lambda r: r['server_rss_kib']/1024 if r.get('server_rss_kib') else None}
        for m in PEAK_METRICS:
            getters[m.split(':')[1]] = lambda r, m=m: (r.get('metrics') or {}).get(m)
        for name, get in getters.items():
            vals = [v for v in map(get, rows) if isinstance(v, (int, float))]
            if vals:
                cols[(s['policy'], s['budget'])][name].append(max(vals))
    return {key: {'peak_'+k: max(v) for k, v in c.items()} for key, c in cols.items()}

TRANSFER = {'load_back_tokens': 'sglang:load_back_tokens_total', 'load_back_bytes': 'sglang:load_back_bytes_total',
            'load_back_s': 'sglang:load_back_duration_seconds_sum', 'load_back_ops': 'sglang:load_back_duration_seconds_count',
            'backup_tokens': 'sglang:hicache_backup_tokens_total', 'backup_bytes': 'sglang:hicache_backup_bytes_total',
            'backup_s': 'sglang:hicache_backup_duration_seconds_sum', 'evicted_tokens': 'sglang:evicted_tokens_total'}

def transfer_profile(trace_rows):
    """Sum of per-task engine counter deltas (end - start) over completed tasks.
    A counter missing at either end makes that quantity unknown, never zero."""
    tot = {k: 0.0 for k in TRANSFER}
    for r in trace_rows:
        a, b = r.get('metrics_at_start'), r.get('metrics_at_end')
        for k, m in TRANSFER.items():
            if tot[k] is None:
                continue
            if not a or not b or m not in a or m not in b:
                tot[k] = None
            else:
                tot[k] += b[m] - a[m]
    if not trace_rows:
        tot = {k: None for k in TRANSFER}
    ops = tot['load_back_ops']
    tot['load_back_mean_ms'] = (1e3*tot['load_back_s']/ops) if ops and tot['load_back_s'] is not None else None
    tot['load_back_gb_s'] = (tot['load_back_bytes']/tot['load_back_s']/1e9
                             if tot['load_back_s'] and tot['load_back_bytes'] is not None else None)
    return {'transfer_'+k: v for k, v in tot.items()}

def agentcache_profile(trace_rows, prompt_tokens):
    """AgentCache reclamation counters summed over completed tasks (the engine resets them per task).
    Empty for policies without the plugin; a task without stats makes the totals unknown."""
    rows = [t.get('agentcache_stats') for t in trace_rows]
    if not rows or all(s is None for s in rows):
        return {}
    if any(s is None or not isinstance(s.get('counters'), dict) for s in rows):
        return {'ac_stats_complete': False}
    tot = defaultdict(float)
    for s in rows:
        for k, v in s['counters'].items():
            if isinstance(v, (int, float)):
                tot[k] += v
    dev = sum(v for k, v in tot.items() if k.endswith('reclaimed_tokens'))
    host = sum(v for k, v in tot.items() if k.endswith('reclaimed_host_tokens'))
    return {'ac_stats_complete': True, 'ac_reclaimed_tokens': dev, 'ac_reclaimed_host_tokens': host,
            'ac_reclaimed_over_P': dev/prompt_tokens if prompt_tokens else None,
            'ac_deprioritized_tokens': sum(v for k, v in tot.items() if k.endswith('deprioritized_tokens')),
            **{'ac_'+k: v for k, v in sorted(tot.items())}}

def lifecycle_profile(event_rows, n_tasks):
    """Cost of the lifecycle calls (open/fork/suspend/resume/abandon) that the client issues
    between requests: client round trip and the engine-side physical time."""
    client = [e['client_event_ms'] for e in event_rows if e.get('client_event_ms') is not None]
    phys = [(e.get('response') or {}).get('physical_ms') for e in event_rows]
    phys = [p for p in phys if isinstance(p, (int, float))]
    return {'lifecycle_events': len(event_rows),
            'lifecycle_client_ms_total': sum(client) if client else 0.0,
            'lifecycle_client_ms_per_task': sum(client)/n_tasks if n_tasks else None,
            'lifecycle_client_ms_p95': quantile(client, .95),
            'lifecycle_physical_ms_total': sum(phys) if phys else None}

def quantile(values, q):
    if not values:
        return None
    x = sorted(values); pos = (len(x)-1)*q
    lo, hi = math.floor(pos), math.ceil(pos)
    return x[lo]+(x[hi]-x[lo])*(pos-lo)

def seed_groups(root):
    """Seeded runs store one manifest per repeat (a list): map each seed's sha to the run's
    group sha so repeats of one configuration pool and pair; the seed sha stays in the row."""
    f = Path(root)/'trace_manifest.json'
    stored = json.loads(f.read_text()) if f.exists() else None
    if not isinstance(stored, list):
        return {}
    group = digest(stored)
    return {digest(x): group for x in stored}

def load_runs(root):
    root = Path(root)
    groups = seed_groups(root)
    runs = []
    for file in sorted(root.glob('*/events.jsonl')):
        state = json.loads((file.parent/'status.json').read_text())
        rows = [json.loads(line) for line in file.read_text().splitlines() if line.strip()]
        for r in rows:
            if r.get('manifest_sha256') in groups:
                r['seed_manifest_sha256'] = r['manifest_sha256']
                r['manifest_sha256'] = groups[r['manifest_sha256']]
        runs.append((state,rows))
    return runs

def write_csv(path, rows):
    path = Path(path)
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys or ['no_data'])
        w.writeheader(); w.writerows(rows)

def summarize(args):
    root = Path(args.runs)
    groups = defaultdict(list)
    traces = defaultdict(list)
    events = defaultdict(list)
    failures = []
    for f in root.glob('*/status.json'):
        s = json.loads(f.read_text())
        if s['status'] != 'ok':
            failures.append({'cell':f.parent.name, **s})
    for state, rows in load_runs(root):
        pending = defaultdict(float)  # lifecycle ms issued since the previous request of the task
        for r in rows:
            key = (r['kind'], r['manifest_sha256'], r['policy'], r['budget'])
            task = (r.get('task_id'), r.get('repeat'))
            if r['type']=='event':
                events[key].append(r)
                pending[task] += r.get('client_event_ms') or 0.0
            if r['type']=='request':
                r['_pre_event_ms'] = pending.pop(task, 0.0)
                groups[key].append(r)
            if r['type']=='trace':
                traces[key].append(r)
    out = Path(args.out); out.mkdir(parents=True, exist_ok=False)
    memory = memory_profile(root)
    result = []
    for key, rows in sorted(groups.items()):
        kind, manifest, policy, budget = key
        ok = [r for r in rows if r['status']=='ok']
        ttft = [r['ttft_ms'] for r in ok if r.get('ttft_ms') is not None]
        switch = [r['ttft_ms'] for r in ok if r['is_switch'] and r.get('ttft_ms') is not None]
        # Same requests, charged with the lifecycle calls issued just before them (the cost a
        # client sees when it must notify the engine before switching branch).
        ttft_ev = [r['ttft_ms']+r.get('_pre_event_ms', 0.0) for r in ok if r.get('ttft_ms') is not None]
        switch_ev = [r['ttft_ms']+r.get('_pre_event_ms', 0.0) for r in ok
                     if r['is_switch'] and r.get('ttft_ms') is not None]
        ts = traces[key]
        ok_ts = [t for t in ts if t['status']=='ok']
        prompt_tokens = sum(r['prompt_tokens'] for r in ok)
        life = lifecycle_profile(events[key], len(ok_ts))
        all_ok = all(t['status']=='ok' for t in ts) and len(ok)==len(rows)
        wall = sum(t['trace_wall_ms'] for t in ts)/1000
        cached_known = bool(ok) and all(type(r.get('cached_tokens')) is int for r in ok)
        result.append({'kind':kind,'manifest_sha256':manifest,'policy':policy,'budget_tokens':budget,
            'observed_requests':len(rows), 'failed_requests':len(rows)-len(ok),
            'completed_traces':sum(t['status']=='ok' for t in ts),
            'failed_traces':sum(t['status']!='ok' for t in ts),
            'ttft_sample_n':len(ttft),'ttft_p50_ms':quantile(ttft,.5),'ttft_p95_ms':quantile(ttft,.95),
            'switch_ttft_sample_n':len(switch),'switch_ttft_p50_ms':quantile(switch,.5),
            'switch_ttft_p95_ms':quantile(switch,.95),
            'ttft_with_lifecycle_p50_ms':quantile(ttft_ev,.5),'ttft_with_lifecycle_p95_ms':quantile(ttft_ev,.95),
            'switch_ttft_with_lifecycle_p50_ms':quantile(switch_ev,.5),
            'switch_ttft_with_lifecycle_p95_ms':quantile(switch_ev,.95),
            'ttft_unavailable_n':len(ok)-len(ttft), 'measured_trace_wall_s':wall,
            'trace_wall_excl_lifecycle_s':wall-life['lifecycle_client_ms_total']/1000,
            'requests_per_s_if_complete':len(ok)/wall if all_ok and wall else None,
            **life, **agentcache_profile(ok_ts, prompt_tokens),
            'native_cached_fraction':sum(r['cached_tokens'] for r in ok)/sum(r['prompt_tokens'] for r in ok)
                 if cached_known else None,
            'budget_fraction': next((r.get('budget_fraction') for r in rows), None),
            **tier_ratios(policy, ok), **memory.get((policy, budget), {}),
            **transfer_profile([t for t in ts if t['status']=='ok'])})
    # Differences against B0 on the same workload and KV cap (negative ΔR/P = less recompute).
    base = {(r['kind'], r['manifest_sha256'], r['budget_tokens']): r for r in result if r['policy']=='B0'}
    for r in result:
        b = base.get((r['kind'], r['manifest_sha256'], r['budget_tokens']))
        for m in ('R_over_P', 'HG_over_P', 'HC_over_P'):
            r['delta_'+m+'_vs_B0'] = (r[m]-b[m]) if b and r[m] is not None and b[m] is not None else None
        r['relative_R_over_P_vs_B0'] = (r['R_over_P']/b['R_over_P']
                                        if b and r['R_over_P'] is not None and b['R_over_P'] else None)
    write_csv(out/'summary.csv',result)
    paired = paired_speedups(root)
    write_csv(out/'paired_speedups.csv',paired)
    plan = json.loads((root/'plan.json').read_text())
    statuses = list(root.glob('*/status.json'))
    complete = len(statuses)==len(plan['cells']) and not failures
    # Resumed runs span several Slurm jobs: every cell must have run on the same GPU model.
    gpus = sorted({str(json.loads(f.read_text()).get('gpu')) for f in statuses})
    md = ['# Observed measurements','',
          f'Full planned matrix completed: **{complete}**. Planned cells: {len(plan["cells"])}; observed cells: {len(statuses)}.',
          f'GPU per cell: {", ".join(gpus)}' + (' — **WARNING: mixed hardware, latency not comparable**' if len(gpus) > 1 else ''),
          '', 'Missing values are unknown, not zero. TTFT requires the first stream event to contain exactly one generated token.',
          'Request quantiles pool measured requests/repeats. Paired confidence intervals resample whole tasks, not requests.',
          'Synthetic task IDs are synthetic samples and do not support real-agent generalization.', '',
          '| Kind | Policy | KV token cap | Requests | Failed | Switch p50 ms | Switch p95 ms | HG/P | HC/P | R/P |',
          '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    fmt = lambda v: 'N/A' if v is None else f'{v:.3f}'
    for r in result:
        md.append(f'| {r["kind"]} | {r["policy"]} | {r["budget_tokens"]} | {r["observed_requests"]} | '
                  f'{r["failed_requests"]} | {fmt(r["switch_ttft_p50_ms"])} | {fmt(r["switch_ttft_p95_ms"])} | '
                  f'{fmt(r["HG_over_P"])} | {fmt(r["HC_over_P"])} | {fmt(r["R_over_P"])} |')
    md += ['', '## Memory and CPU-GPU transfers', '',
           '| Policy | KV token cap | Peak GPU MiB | Peak server RSS MiB | Peak host-tier tokens | Load-back tokens | Load-back GB | Mean load-back ms | Backup GB | Evicted tokens |',
           '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    gb = lambda v: 'N/A' if v is None else f'{v/1e9:.3f}'
    num = lambda v: 'N/A' if v is None else f'{v:.0f}'
    for r in result:
        md.append(f'| {r["policy"]} | {r["budget_tokens"]} | {num(r.get("peak_gpu_mem_used_mib"))} | '
                  f'{num(r.get("peak_server_rss_mib"))} | {num(r.get("peak_hicache_host_used_tokens"))} | '
                  f'{num(r["transfer_load_back_tokens"])} | {gb(r["transfer_load_back_bytes"])} | '
                  f'{fmt(r["transfer_load_back_mean_ms"])} | {gb(r["transfer_backup_bytes"])} | {num(r["transfer_evicted_tokens"])} |')
    md += ['', '## Effect vs B0, lifecycle cost and AgentCache reclamation', '',
           'ΔR/P and ΔHG/P are policy minus B0 at the same workload and KV cap (ΔR/P < 0 = less recompute). '
           '"+lifecycle" charges each request with the lifecycle calls issued right before it; '
           'wall excl. lifecycle removes their client round trips.', '',
           '| Policy | KV token cap | ΔR/P | ΔHG/P | Switch p50 ms | Switch p50 +lifecycle ms | Lifecycle ms/task | Wall s | Wall excl. lifecycle s | Reclaimed tokens | Reclaimed/P | Reclaimed host tokens |',
           '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in result:
        md.append(f'| {r["policy"]} | {r["budget_tokens"]} | {fmt(r["delta_R_over_P_vs_B0"])} | '
                  f'{fmt(r["delta_HG_over_P_vs_B0"])} | {fmt(r["switch_ttft_p50_ms"])} | '
                  f'{fmt(r["switch_ttft_with_lifecycle_p50_ms"])} | {fmt(r["lifecycle_client_ms_per_task"])} | '
                  f'{fmt(r["measured_trace_wall_s"])} | {fmt(r["trace_wall_excl_lifecycle_s"])} | '
                  f'{num(r.get("ac_reclaimed_tokens"))} | {fmt(r.get("ac_reclaimed_over_P"))} | '
                  f'{num(r.get("ac_reclaimed_host_tokens"))} |')
    md += ['', '## Failure records', '', '```json',json.dumps(failures,indent=2),'```','',
           "HG/P, HC/P and R/P use the engine's native per-request accounting (cached_tokens[_details]);",
           'page-boundary recomputation is invisible to the client. Peak GPU memory is process-level and includes',
           'the preallocated KV pool, so it does not measure freed KV; use AgentCache event counters for reclamation.']
    (out/'summary.md').write_text('\n'.join(md)+'\n')
    return {'out':str(out),'matrix_complete':complete,'groups':len(result),'failed_cells':len(failures),'gpus':gpus}

def paired_speedups(root):
    config = json.loads((root/'config.json').read_text())
    expected = set(range(config['repeats']))
    # Seeded runs: a task belongs to one seed, so it is paired within that single repeat.
    f = Path(root)/'trace_manifest.json'
    stored = json.loads(f.read_text()) if f.exists() else None
    task_repeats = ({t['task_id']: {r} for r, x in enumerate(stored) for t in x['traces']}
                    if isinstance(stored, list) else {})
    data = defaultdict(dict)
    excl = defaultdict(dict)  # same wall time minus the client round trips of lifecycle calls
    for state, rows in load_runs(root):
        if state['status']!='ok':
            continue
        life = defaultdict(float)
        for r in rows:
            if r['type']=='event':
                life[(r['task_id'], r['repeat'])] += r.get('client_event_ms') or 0.0
            if r['type']=='trace' and r['status']=='ok':
                key = (r['kind'],r['manifest_sha256'],r['budget'],r['policy'],r['task_id'])
                data[key][r['repeat']]=r['trace_wall_ms']
                excl[key][r['repeat']]=r['trace_wall_ms']-life.pop((r['task_id'], r['repeat']), 0.0)
    def geo(ratios):
        logs=[math.log(x) for x in ratios]
        rng=random.Random(42)
        draws=[math.exp(statistics.mean(rng.choices(logs,k=len(logs)))) for _ in range(2000)]
        return (math.exp(statistics.mean(logs)), quantile(draws,.025) if len(ratios)>1 else None,
                quantile(draws,.975) if len(ratios)>1 else None)
    output=[]
    for kind,manifest,budget,policy in sorted(set(k[:4] for k in data)):
        if policy in ('B0','NC'):
            continue
        tasks=sorted(k[4] for k in data if k[:4]==(kind,manifest,budget,policy))
        ratios=[]; ratios_excl=[]
        for task in tasks:
            ka, kb = (kind,manifest,budget,policy,task), (kind,manifest,budget,'B0',task)
            a=data.get(ka,{}); b=data.get(kb,{})
            want = task_repeats.get(task, expected)
            if set(a)==want and set(b)==want:
                ratios.append(statistics.mean(b.values())/statistics.mean(a.values()))
                ratios_excl.append(statistics.mean(excl[kb].values())/statistics.mean(excl[ka].values()))
        if not ratios:
            continue
        g, lo, hi = geo(ratios); ge, loe, hie = geo(ratios_excl)
        output.append({'kind':kind,'manifest_sha256':manifest,'budget_tokens':budget,'policy':policy,
                       'baseline':'B0','paired_tasks':len(ratios),'excluded_unpaired_tasks':len(tasks)-len(ratios),
                       'geometric_mean_wall_speedup':g, 'ci95_low':lo, 'ci95_high':hi,
                       'geometric_mean_wall_speedup_excl_lifecycle':ge,
                       'ci95_low_excl_lifecycle':loe, 'ci95_high_excl_lifecycle':hie})
    return output

def compare(args):
    by_order = getattr(args,'match','event')=='request_order'
    def collect(root, policy):
        # 'event': same manifest, keyed by event id. 'request_order' (E4): a perturbed
        # manifest moves close events, so requests are keyed by their ordinal within the
        # task and their prompt hash must agree.
        d={}; ordinal=defaultdict(int)
        for state,rows in load_runs(root):
            if state['status']!='ok':
                raise ValueError('Correctness comparison requires completed runs')
            for r in rows:
                if r['type']=='request' and r['policy']==policy:
                    if by_order:
                        o=(r['budget'],r['repeat'],r['task_id']); ordinal[o]+=1
                        k=(r['model_revision'],*o,ordinal[o],r['prompt_sha256'])
                    else:
                        k=(r['manifest_sha256'],r['model_revision'],r['budget'],r['repeat'],r['task_id'],r['event_id'])
                    if k in d:
                        raise ValueError('Duplicate comparison key')
                    d[k]=r
        if not d:
            raise ValueError('No requests for '+policy)
        return d
    ref=collect(args.reference,getattr(args,'reference_policy','NC')); candidate=collect(args.candidate,args.policy)
    if by_order:
        # E4 may run a subset of the reference's (budget, repeat) cells; compare those cells in full.
        cells={k[1:3] for k in candidate}
        ref={k:v for k,v in ref.items() if k[1:3] in cells}
    if set(ref)!=set(candidate):
        raise ValueError('Comparison requires identical manifest, model, budgets, repeats, tasks and events')
    mismatches=[]; text_only=0; max_lp=None; lp_n=0; max_top=None; top_n=0
    for k,a in ref.items():
        b=candidate[k]
        la, lb = a.get('output_token_logprobs'), b.get('output_token_logprobs')
        if la is not None and lb is not None:
            # Compare positions only while both runs decoded the same tokens.
            ia, ib = a.get('output_ids') or [], b.get('output_ids') or []
            n = next((i for i,(x,y) in enumerate(zip(ia,ib)) if x!=y), min(len(ia),len(ib),len(la),len(lb)))
            diffs = [abs(x-y) for x,y in zip(la[:n],lb[:n]) if x is not None and y is not None]
            if diffs:
                max_lp = max(diffs) if max_lp is None else max(max_lp, max(diffs)); lp_n += len(diffs)
            # Closest available stand-in for the paper's logit error: the top-k log-probabilities
            # (SGLang does not return full-vocabulary logits), compared token by token.
            ta, tb = a.get('output_top_logprobs') or [], b.get('output_top_logprobs') or []
            for ra, rb in zip(ta[:n], tb[:n]):
                da = {t: v for v, t in ra if v is not None}; db = {t: v for v, t in rb if v is not None}
                td = [abs(da[t]-db[t]) for t in da.keys() & db.keys()]
                if td:
                    max_top = max(td) if max_top is None else max(max_top, max(td)); top_n += len(td)
        if a['prompt_sha256']!=b['prompt_sha256']:
            raise ValueError('Prompt hash mismatch')
        if a.get('output_ids') is not None and b.get('output_ids') is not None:
            equal=a['output_ids']==b['output_ids']
        else:
            if a.get('text') is None or b.get('text') is None:
                raise ValueError('Neither comparable output IDs nor text present')
            equal=a['text']==b['text']; text_only+=1
        if not equal:
            mismatches.append({'key':k,'reference':a.get('text'),'candidate':b.get('text')})
    atol = getattr(args,'logprob_atol',None)
    lp_ok = None if max_lp is None or atol is None else max_lp <= atol
    result={'requests':len(ref),'matching':len(ref)-len(mismatches),'text_only_comparisons':text_only,
            'mismatches':mismatches,'max_abs_logprob_diff':max_lp,'logprob_positions':lp_n,
            'max_abs_topk_logprob_diff':max_top,'topk_logprob_values':top_n,
            'logprob_atol':atol,'logprob_within_tolerance':lp_ok,
            'passed':not mismatches and lp_ok is not False,
            'limitation':'Token equality plus sampled-token and top-k logprob error (E0 runs record logprobs). '
                         'SGLang does not return full-vocabulary logits; allocator/copy invariants are '
                         'covered by engine/acceptance.py.'}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result,indent=2))
    if mismatches:
        raise RuntimeError(f'Output mismatch: see {args.out}; do not claim correctness')
    if lp_ok is False:
        raise RuntimeError(f'Logprob error {max_lp} exceeds tolerance {atol}: see {args.out}')
    return result
