"""Sandbox concurrent replay (not part of the agentcache package): N agents share one server and one KV pool.

Each agent thread takes the next task from a shared queue and replays it with runner.replay
(lifecycle events + requests, its own namespace). The cache is reset once per cell, never between
tasks, so agents compete for the same KV capacity. The server runs with
--max-running-requests N so requests from different agents are batched together.
Cells = policy x budget x concurrency; one server per cell; a cell that did not finish is moved
to _interrupted and rerun from scratch on resume.
Per cell: events_aK.jsonl (one per agent), summary.json (makespan, throughput, TTFT, R/P).
"""
import json
import os
import platform
import queue
import random
import threading
import time
from pathlib import Path

from agentcache.http import Client
from agentcache.runner import (AGENTCACHE, HICACHE, Sampler, capability, command, gpu_name, load_config,
                     port_free, replay, reset, scrape, start_server, stop, values_for, verify_server,
                     resolve_budgets)
from agentcache.traces import digest, read, validate


class CellCapped(Exception):
    """The cell hit its wall-clock cap: stop sending requests (a thrashing cell must still end inside one job)."""


class CapClient(Client):
    def __init__(self, base, timeout, deadline):
        super().__init__(base, timeout)
        self.deadline = deadline
    def generate(self, *a, **k):
        if time.perf_counter() > self.deadline:
            raise CellCapped()
        return super().generate(*a, **k)


def concurrent_command(c, cell):
    argv = command(c, cell)
    i = argv.index('--max-running-requests')
    argv[i + 1] = str(cell['concurrency'])
    return argv


def pct(xs, q):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def summarize_cell(folder, makespan_s, metrics_start, metrics_end):
    reqs = []
    for f in sorted(folder.glob('events_a*.jsonl')):
        reqs += [r for r in map(json.loads, f.read_text().splitlines())
                 if r.get('type') == 'request' and r.get('status') == 'ok']
    P = sum(r['prompt_tokens'] for r in reqs)
    cached = sum(r['cached_tokens'] or 0 for r in reqs)
    gen = sum(r['completion_tokens'] for r in reqs)
    ttft = [r['ttft_ms'] for r in reqs]
    sw = [r['ttft_ms'] for r in reqs if r.get('is_switch')]
    out = {'requests': len(reqs), 'prompt_tokens': P, 'recomputed_tokens': P - cached,
           'R_over_P': (P - cached) / P if P else None, 'makespan_s': makespan_s,
           'throughput_req_s': len(reqs) / makespan_s if makespan_s else None,
           'throughput_gen_tok_s': gen / makespan_s if makespan_s else None,
           'ttft_p50_ms': pct(ttft, 0.5), 'ttft_p95_ms': pct(ttft, 0.95),
           'switch_ttft_p50_ms': pct(sw, 0.5), 'switch_ttft_p95_ms': pct(sw, 0.95),
           'latency_p50_ms': pct([r['latency_ms'] for r in reqs], 0.5)}
    if metrics_start and metrics_end and 'error' not in metrics_start and 'error' not in metrics_end:
        k = 'sglang:evicted_tokens_total'
        if k in metrics_start and k in metrics_end:
            out['evicted_tokens'] = metrics_end[k] - metrics_start[k]
    return out


def run_concurrent(args):
    c = load_config(args.config)
    w = read(args.traces)
    if w['meta'].get('toy') and not c.get('allow_toy'):
        raise ValueError('Toy tokenizer traces are CPU-only. Generate real token IDs first.')
    if not Path(c['model_path']).is_dir():
        raise ValueError('model_path must be an immutable local snapshot directory')
    audit = validate(w)
    budgets = resolve_budgets(c, audit)
    cells = [{'policy': p, **b, 'concurrency': n, 'repeat': 0}
             for p in c['policies'] for b in budgets for n in c['concurrency']]
    random.Random(c['seed']).shuffle(cells)
    root = Path(args.out)
    if (root / 'plan.json').exists():
        if digest(json.loads((root / 'trace_manifest_sha.json').read_text())) != digest(digest(w)):
            raise ValueError('Resume: traces differ from the stored run manifest')
        cells = json.loads((root / 'plan.json').read_text())['cells']
    else:
        root.mkdir(parents=True, exist_ok=False)
        (root / 'plan.json').write_text(json.dumps({'audit': audit, 'cells': cells}, indent=2))
        (root / 'config.json').write_text(json.dumps(c, indent=2))
        (root / 'trace_manifest_sha.json').write_text(json.dumps(digest(w)))
    base = f"http://127.0.0.1:{c['port']}"
    port_free(c['port'])
    deadline = getattr(args, 'deadline', None)
    cell_s = [900.0]
    results = []
    for idx, cell in enumerate(cells):
        name = f"{idx:03d}_{cell['policy']}_{cell['budget']}_n{cell['concurrency']}"
        folder = root / name
        if folder.exists():
            old = json.loads((folder / 'status.json').read_text()) if (folder / 'status.json').exists() else {}
            if old.get('status') == 'ok':
                results.append(old); continue
            keep = root / '_interrupted'; keep.mkdir(exist_ok=True)
            k = 1
            while (keep / f'{name}.partial{k}').exists():
                k += 1
            folder.rename(keep / f'{name}.partial{k}')
        if deadline is not None and time.time() + 1.25 * max(cell_s) > deadline:
            print(f'Deadline: {name} needs ~{1.25*max(cell_s):.0f}s; stopping for resume', flush=True)
            return {'status': 'incomplete', 'out': str(root), 'next_cell': name}
        folder.mkdir()
        t_cell = time.time()
        argv = concurrent_command(c, cell)
        (folder / 'command.json').write_text(json.dumps(argv, indent=2))
        state = {'status': 'starting', **cell, 'gpu': gpu_name(), 'node': platform.node(),
                 'slurm_job_id': os.environ.get('SLURM_JOB_ID')}
        print('Starting', name, flush=True)
        proc = server_log = sampler = None
        try:
            proc, server_log = start_server(c, argv, folder, base)
            client = Client(base, c['request_timeout_s'])
            info = client.request('/server_info')
            (folder / 'server_info.json').write_text(json.dumps(info, indent=2))
            verify_server(info, c, cell)
            mr = values_for(info, 'max_running_requests')
            if mr and any(x != cell['concurrency'] for x in mr):
                raise RuntimeError(f'max_running_requests must be {cell["concurrency"]}; got {mr}')
            if cell['policy'] in AGENTCACHE:
                state['agentcache_capabilities'] = capability(client, c, host_tier=cell['policy'] in HICACHE)
            first = next(e for e in w['traces'][0]['events'] if e['op'] == 'request')
            for _ in range(c['warmup_requests']):
                client.generate(first['input_ids'], first['max_new_tokens'])
            reset(client, cell['policy'])
            sampler = Sampler(base, proc.pid, folder / 'memory.jsonl', c.get('memory_sample_s', 0.5))
            sampler.start()
            traces = list(w['traces'])
            random.Random(c['seed']).shuffle(traces)   # same task order for every cell
            tasks = queue.Queue()
            for t in traces:
                tasks.put(t)
            meta = {**cell, 'run_id': name, 'kind': w['meta']['kind'], 'manifest_sha256': digest(w)}
            errors, capped = [], []
            cap_s = c.get('cell_cap_s', 1080)   # fits a 30-min interactive job with server startup

            def agent(a):
                cl = CapClient(base, c['request_timeout_s'], t0 + cap_s)
                with (folder / f'events_a{a}.jsonl').open('w') as log:
                    while not errors:
                        if time.perf_counter() - t0 > cap_s:   # thrashing cell: stop taking tasks, report what finished
                            capped.append(a); return
                        try:
                            t = tasks.get_nowait()
                        except queue.Empty:
                            return
                        try:
                            replay(cl, t, cell['policy'], name, {**meta, 'agent': a}, log)
                        except CellCapped:   # in-flight task cut at the cap; its finished requests stay valid
                            capped.append(a); return
                        except Exception as exc:   # stop every agent: the cell is invalid
                            errors.append(f'agent {a} task {t["task_id"]}: {type(exc).__name__}: {exc}')
                            return
            m0 = scrape(base)
            t0 = time.perf_counter()
            threads = [threading.Thread(target=agent, args=(a,), daemon=True) for a in range(cell['concurrency'])]
            for th in threads:
                th.start()
            for th in threads:
                th.join()
            makespan = time.perf_counter() - t0
            if errors:
                raise RuntimeError('; '.join(errors[:3]))
            m1 = scrape(base)
            if cell['policy'] in AGENTCACHE:
                state['agentcache_stats'] = client.request('/agentcache/stats')
            state['summary'] = summarize_cell(folder, makespan, m0, m1)
            state['summary'].update(capped=bool(capped), tasks_total=len(traces),
                                    tasks_done=sum(1 for f in folder.glob('events_a*.jsonl') for l in f.read_text().splitlines()
                                                   if '"type": "trace"' in l and '"status": "ok"' in l))
            state['status'] = 'ok'
            cell_s.append(time.time() - t_cell)
        except Exception as exc:
            state.update(status='error', error_class=type(exc).__name__, error=str(exc))
            raise
        finally:
            if sampler is not None:
                sampler.stop()
            if proc is not None:
                stop(proc)
            if server_log is not None:
                server_log.close()
            (folder / 'status.json').write_text(json.dumps(state, indent=2))
        print('Completed', name, json.dumps(state['summary']), flush=True)
        results.append(state)
    (root / 'complete.json').write_text(json.dumps({'cells': len(cells), 'finished_unix': time.time()}) + '\n')
    return {'status': 'ok', 'out': str(root),
            'cells': [{k: r[k] for k in ('policy', 'budget', 'concurrency')} | {
                'R_over_P': r['summary']['R_over_P'], 'makespan_s': r['summary']['makespan_s']}
                for r in results]}
