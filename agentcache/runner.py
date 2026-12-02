import importlib.metadata
import json
import math
import os
from pathlib import Path
import platform
import random
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from .http import Client
from .traces import digest, read, validate

POLICIES = {'NC', 'B0', 'B1', 'B1_branch', 'B2', 'B3', 'A0', 'A1'}
# Policy -> engine features. Table 1 of the report: B2 = HiCache, B3 = session + HiCache,
# A1 = AgentCache lifecycle policy + HiCache host tier.
HICACHE = {'B2', 'B3', 'A1'}
SESSION_TASK = {'B1', 'B3'}          # one upstream session per task
SESSION_BRANCH = {'B1_branch'}       # one upstream session per branch, closed on abandon
AGENTCACHE = {'A0', 'A1'}
HICACHE_DEFAULTS = {'hicache_ratio': 2.0, 'hicache_write_policy': 'write_through',
                    'hicache_io_backend': 'kernel'}

def load_config(path):
    c = json.loads(Path(path).read_text())
    if not set(c['policies']) <= POLICIES or not c['policies']:
        raise ValueError('Unsupported or empty policy list')
    if len(set(c['policies'])) != len(c['policies']):
        raise ValueError('Duplicate policies')
    if c['repeats'] < 1:
        raise ValueError('Positive repetitions required')
    if 'budget_fractions' not in c and (not c.get('budgets') or min(c['budgets']) < 1):
        raise ValueError('Positive budgets (or budget_fractions with a basis) required')
    reserved = {'--model-path','--host','--port','--dtype','--context-length',
                '--max-total-tokens','--max-running-requests','--stream-interval',
                '--mem-fraction-static','--radix-eviction-policy','--disable-radix-cache',
                '--enable-session-radix-cache','--enable-hierarchical-cache','--hicache-ratio',
                '--hicache-size','--hicache-write-policy','--hicache-io-backend',
                '--hicache-host-memory-fraction','--enable-metrics','--enable-cache-report'}
    for arg in c.get('extra_server_args', []) + c.get('agentcache_server_args', []):
        if arg.split('=')[0] in reserved:
            raise ValueError('Do not override controlled flag '+arg)
    if 'budget_fractions' in c:
        if c.get('budget_basis') not in ('working_set', 'bmax'):
            raise ValueError("budget_fractions needs budget_basis 'working_set' or 'bmax'")
        if not c['budget_fractions'] or any(not 0 < f <= 1 for f in c['budget_fractions']):
            raise ValueError('budget_fractions must lie in (0, 1]')
    if os.environ.get('AGENTCACHE_PORT'):  # per-job port on shared cluster nodes
        c['port'] = int(os.environ['AGENTCACHE_PORT'])
    for key, value in HICACHE_DEFAULTS.items():
        c.setdefault(key, value)
    if not c['hicache_ratio'] > 1:
        raise ValueError('hicache_ratio must exceed 1 (host pool larger than device pool)')
    return c

ENGINE_MARGIN = 8  # tokens SGLang needs beyond prompt+output (max_req_len = cap-1, input <= max_req_len-5)

def resolve_budgets(c, audit):
    """Absolute KV token caps for the plan.

    Explicit 'budgets' are used verbatim (midterm protocol). With 'budget_fractions',
    each fraction multiplies a measured basis: 'bmax' (engine capacity from
    `calibrate`) or 'working_set' (largest per-task distinct KV footprint). Every cap
    must hold the largest single request, otherwise the cell is infeasible rather
    than a policy failure."""
    if 'budget_fractions' not in c:
        return [{'budget': b, 'budget_fraction': None, 'budget_basis': 'absolute'} for b in c['budgets']]
    if c['budget_basis'] == 'bmax':
        bmax = json.loads(Path(c['bmax_file']).read_text())
        if bmax.get('mem_fraction_static') != c['mem_fraction_static'] or bmax.get('model_revision') != c['model_revision']:
            raise ValueError('Bmax calibration does not match this model/mem_fraction_static')
        basis = bmax['bmax_tokens']
    else:
        basis = audit['max_task_working_set_tokens']
    page = c.get('page_size', 1)
    align = lambda x: -(-math.ceil(x) // page) * page
    # budget_floor='largest_request': on workloads whose working set is about one request
    # (low branching, linear control) a fraction cannot create pressure without being
    # infeasible; raise the cap to the tightest feasible value and record that it was raised.
    floor = c.get('budget_floor')
    if floor not in (None, 'largest_request'):
        raise ValueError(f'Unknown budget_floor {floor!r}')
    # SGLang caps a request at cap-1 tokens and shortens generation to fit, so a cap equal to
    # the largest request truncates its output (delta_e1_linear, 25/11): keep ENGINE_MARGIN spare.
    need = audit['max_active_tokens'] + ENGINE_MARGIN
    out, seen = [], set()
    for f in c['budget_fractions']:
        b = align(f * basis); clamped = False
        if b < need:
            if floor != 'largest_request':
                raise ValueError(f'Budget {f} x {basis} = {b} tokens cannot hold the largest request '
                                 f'({audit["max_active_tokens"]} + {ENGINE_MARGIN}); infeasible, not a policy result')
            b, clamped = align(need), True
        if b in seen:
            continue  # two fractions clamped to the same cap: one cell set, not duplicates
        seen.add(b)
        out.append({'budget': b, 'budget_fraction': f, 'budget_basis': c['budget_basis'], 'basis_tokens': basis,
                    'budget_clamped': clamped, 'effective_fraction': round(b / basis, 4)})
    return out

def plan(c, workload, seeds=()):
    audit = validate(workload)
    # Seeded repeats (paper: three seeds per configuration): caps come from the first
    # manifest so every seed shares them, but must hold the largest request of any seed.
    if seeds:
        audit = {**audit, 'max_active_tokens': max([audit['max_active_tokens']] +
                                                   [validate(x)['max_active_tokens'] for x in seeds])}
    budgets = resolve_budgets(c, audit)
    cells = [{'policy': p, **b, 'repeat': r}
             for p in c['policies'] for b in budgets for r in range(c['repeats'])]
    random.Random(c['seed']).shuffle(cells)
    gen = sum(e['max_new_tokens'] for t in workload['traces'] for e in t['events'] if e['op'] == 'request')
    return {'audit': audit, 'cells': cells,
            'cost': {'cells': len(cells), 'requests_per_cell': audit['requests'],
                     'generated_tokens_per_cell': gen, 'generated_tokens_total': gen * len(cells)},
            'note': 'Concurrency=1. Each cell restarts the server. Each task is isolated by cache reset.'}

def command(c, cell):
    args = [sys.executable, '-m', 'sglang.launch_server', '--model-path', c['model_path'],
        '--host', '127.0.0.1', '--port', str(c['port']), '--dtype', c['dtype'],
        '--context-length', str(c['context_length']),
        '--max-running-requests', '1', '--stream-interval', '1',
        '--mem-fraction-static', str(c['mem_fraction_static']), '--radix-eviction-policy', 'lru']
    if cell.get('budget') is not None:  # None only for Bmax calibration
        args += ['--max-total-tokens', str(cell['budget'])]
    policy = cell['policy']
    if policy in SESSION_TASK | SESSION_BRANCH:
        args += ['--enable-session-radix-cache']
    if policy == 'NC':
        args += ['--disable-radix-cache']
    if policy in HICACHE:
        args += ['--enable-hierarchical-cache', '--hicache-ratio', str(c['hicache_ratio']),
                 '--hicache-write-policy', c['hicache_write_policy'],
                 '--hicache-io-backend', c['hicache_io_backend']]
    if c.get('enable_metrics', True):
        args += ['--enable-metrics']
    args += c.get('extra_server_args', [])
    if policy in AGENTCACHE:
        args += c.get('agentcache_server_args', [])
    return args

def values_for(obj, key):
    out = []
    if isinstance(obj, dict):
        if key in obj:
            out.append(obj[key])
        for value in obj.values():
            out.extend(values_for(value, key))
    elif isinstance(obj, list):
        for value in obj:
            out.extend(values_for(value, key))
    return out

def verify_server(info, c, cell):
    # Fail closed if the pinned version changes its schema. Adapt and document it.
    actual = values_for(info, 'max_total_num_tokens')
    if cell.get('budget') is not None and (not actual or any(type(x) is not int or x != cell['budget'] for x in actual)):
        raise RuntimeError(f'Effective KV capacity must equal requested cap; got {actual}. Inspect server_info.')
    policy = cell['policy']
    hicache = policy in HICACHE
    checks = [('disable_radix_cache', policy == 'NC'),
              ('enable_session_radix_cache', policy in SESSION_TASK | SESSION_BRANCH)]
    if hicache or values_for(info, 'enable_hierarchical_cache'):
        checks.append(('enable_hierarchical_cache', hicache))
    if hicache:
        checks += [('hicache_ratio', float(c['hicache_ratio'])),
                   ('hicache_write_policy', c['hicache_write_policy']),
                   ('hicache_io_backend', c['hicache_io_backend'])]
    for field, expected in checks:
        vals = values_for(info, field)
        if field == 'hicache_ratio':
            vals = [float(x) for x in vals if x is not None]
        if not vals or any(x != expected for x in vals):
            raise RuntimeError(f'Cannot verify {field}={expected}; got {vals}')

def capability(client, c, host_tier=False):
    # Project-specific endpoint (engine/agentcache_sglang). It is NOT provided by unmodified SGLang.
    x = client.request('/agentcache/capabilities')
    required = {'schema': 1, 'physical_reclamation': True, 'exact_context': True,
                'patch_commit': c['agentcache_patch_commit'], 'host_tier': bool(host_tier),
                'sync_transfers': '--agentcache-sync-transfers' in c.get('agentcache_server_args', []),
                'priority_only': '--agentcache-priority-only' in c.get('agentcache_server_args', [])}
    bad = {k: (x.get(k), v) for k, v in required.items() if x.get(k) != v}
    if bad:
        raise RuntimeError(f'AgentCache engine capability check failed {bad}; no A0/A1 measurement allowed')
    return x

def server_env(c):
    """Server environment: engine_pythonpath puts the AgentCache SGLang plugin on the path.
    It is set for every policy of a config, so baselines run on the same (inert) engine build."""
    env = dict(os.environ)
    env.update(c.get('engine_env') or {})   # e.g. the tree-core backend, same for every policy
    extra = c.get('engine_pythonpath')
    if extra:
        env['PYTHONPATH'] = extra + (os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    return env

PLUGIN_FLAGS = {'--agentcache-sync-transfers', '--agentcache-priority-only'}  # consumed by the plugin, not by SGLang's argparse

def reset(client, policy):
    if policy in AGENTCACHE:
        client.request('/agentcache/reset', {}, 'POST')
    client.request('/flush_cache?timeout=30', {}, 'POST')

def lifecycle(client, policy, namespace, event):
    if policy in AGENTCACHE:
        body = dict(event, session_id=namespace)
        response = client.request('/agentcache/event', body, 'POST')
        if response.get('success') is not True or response.get('ack_event_id') != event['id']:
            raise RuntimeError('AgentCache event was not acknowledged')
        return response
    if policy in SESSION_BRANCH and event['op'] == 'abandon':
        return client.request('/close_session', {'session_id': namespace+'/'+event['branch']}, 'POST')
    return None

METRICS = ('sglang:kv_available_tokens', 'sglang:full_token_usage', 'sglang:token_usage',
           'sglang:num_used_tokens', 'sglang:evicted_tokens_total', 'sglang:cached_tokens_total',
           'sglang:hicache_host_used_tokens', 'sglang:hicache_host_total_tokens',
           'sglang:hicache_backup_tokens_total', 'sglang:hicache_backup_bytes_total',
           'sglang:hicache_dropped_tokens_total', 'sglang:kv_evictable_tokens',
           # CPU<->GPU transfer accounting (HiCache): tokens, bytes and time spent.
           'sglang:load_back_tokens_total', 'sglang:load_back_bytes_total',
           'sglang:load_back_duration_seconds_sum', 'sglang:load_back_duration_seconds_count',
           'sglang:hicache_backup_duration_seconds_sum', 'sglang:hicache_backup_duration_seconds_count',
           'sglang:eviction_duration_seconds_sum', 'sglang:eviction_duration_seconds_count')

def parse_metrics(text):
    """Sum selected Prometheus samples over their label sets (single-GPU server)."""
    out = {}
    for line in text.splitlines():
        if not line or line[0] == '#':
            continue
        name = line.split('{', 1)[0].split(' ', 1)[0]
        if name in METRICS:
            try:
                out[name] = out.get(name, 0.0) + float(line.rsplit(' ', 1)[1])
            except ValueError:
                continue
    return out

def scrape(base, timeout=5):
    try:
        with urllib.request.urlopen(base + '/metrics', timeout=timeout) as r:
            return parse_metrics(r.read().decode())
    except Exception as exc:  # A missing sample is unknown, never zero.
        return {'error': type(exc).__name__}

def process_group_rss_kib(pgid):
    """Resident memory of every process in the server's process group (Linux /proc)."""
    total, seen = 0, 0
    for d in Path('/proc').glob('[0-9]*'):
        try:
            fields = (d / 'stat').read_text().rsplit(')', 1)[1].split()
            if int(fields[2]) != pgid:
                continue
            for line in (d / 'status').read_text().splitlines():
                if line.startswith('VmRSS:'):
                    total += int(line.split()[1]); seen += 1
        except (OSError, IndexError, ValueError):
            continue
    return total if seen else None

def gpu_memory_mib():
    try:
        r = subprocess.run(['nvidia-smi', '--query-gpu=memory.used,memory.total,utilization.gpu',
                            '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=10)
        used, total, util = (float(x) for x in r.stdout.strip().splitlines()[0].split(','))
        return {'gpu_mem_used_mib': used, 'gpu_mem_total_mib': total, 'gpu_util_pct': util}
    except Exception as exc:
        return {'gpu_error': type(exc).__name__}

def gpu_name():
    """GPU model + memory of the device this job sees; jobs may land on different nodes."""
    try:
        r = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total,driver_version',
                            '--format=csv,noheader'], capture_output=True, text=True, timeout=10)
        return r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else None
    except Exception:
        return None

class Sampler(threading.Thread):
    """Background memory profile for one cell: GPU memory (process-level, includes the
    preallocated KV pool, so it is NOT a measure of freed KV), server RSS (host pool),
    and engine KV/HiCache gauges. Rows go to memory.jsonl."""
    def __init__(self, base, pgid, path, interval, append=False):
        super().__init__(daemon=True)
        self.base, self.pgid, self.interval = base, pgid, interval
        self.file, self.halt = open(path, 'a' if append else 'w'), threading.Event()
    def run(self):
        while not self.halt.is_set():
            row = {'t_ns': time.time_ns(), **gpu_memory_mib(), 'server_rss_kib': process_group_rss_kib(self.pgid),
                   'metrics': scrape(self.base)}
            self.file.write(json.dumps(row) + '\n'); self.file.flush()
            self.halt.wait(self.interval)
    def stop(self):
        self.halt.set(); self.join(timeout=30); self.file.close()

class Pause(Exception):
    """Raised between tasks when the next one would not finish before the job deadline."""


def read_tasks_done(folder):
    f = folder/'tasks_done.jsonl'
    return [json.loads(l) for l in f.read_text().splitlines() if l.strip()] if f.exists() else []


def replay(client, trace, policy, run_id, metadata, log, logprobs=None, metrics_base=None):
    namespace = run_id+'/'+trace['task_id']
    last_branch = None
    # Engine counters are cumulative per server; per-task deltas need both ends.
    metrics_start = scrape(metrics_base) if metrics_base else None
    start = time.perf_counter_ns()
    n = 0
    # Stream to disk on every event; failures cannot silently disappear.
    def write(row):
        log.write(json.dumps({**metadata, **row})+'\n'); log.flush()
    try:
        for e in trace['events']:
            if e['op'] != 'request':
                t = time.perf_counter_ns()
                response = lifecycle(client, policy, namespace, e)
                write({'type': 'event', 'task_id': trace['task_id'], 'event_id': e['id'],
                       'op': e['op'], 'branch': e['branch'],
                       'client_event_ms': (time.perf_counter_ns()-t)/1e6,
                       'response': response})
                continue
            extra = {}
            if policy in SESSION_TASK:
                extra['session_id'] = namespace
            elif policy in SESSION_BRANCH:
                extra['session_id'] = namespace+'/'+e['branch']
            elif policy in AGENTCACHE:
                extra['agentcache'] = {'session_id': namespace, 'branch_id': e['branch']}
            row = {'type':'request', 'task_id':trace['task_id'], 'event_id':e['id'],
                   'branch':e['branch'], 'prompt_sha256':digest(e['input_ids']),
                   'is_switch': last_branch is not None and last_branch != e['branch'],
                   'status':'ok'}
            try:
                result = client.generate(e['input_ids'], e['max_new_tokens'], extra, logprobs=logprobs)
            except Exception as exc:
                write({**row, 'status':'error', 'error_class':type(exc).__name__, 'error':str(exc)})
                raise
            write({**row, **result})
            last_branch = e['branch']; n += 1
        if policy in SESSION_TASK:
            client.request('/close_session', {'session_id':namespace}, 'POST')
        row = {'type':'trace', 'task_id':trace['task_id'], 'status':'ok', 'requests':n,
               'trace_wall_ms':(time.perf_counter_ns()-start)/1e6}
        if policy in AGENTCACHE:  # engine-side reclamation counters for this task (reset before the next)
            row['agentcache_stats'] = client.request('/agentcache/stats')
        if metrics_base:  # Engine counters at task end, before the next reset.
            row['metrics_at_start'] = metrics_start
            row['metrics_at_end'] = scrape(metrics_base)
        write(row)
    except Exception as exc:
        write({'type':'trace', 'task_id':trace['task_id'], 'status':'error', 'requests':n,
               'trace_wall_ms':(time.perf_counter_ns()-start)/1e6, 'error':str(exc)})
        raise  # Restart/reinspect; a timeout can leave a request active on the server.

def start_server(c, argv, folder, base):
    log = (folder/'server.log').open('w')
    proc = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                            env=server_env(c))
    try:
        deadline = time.monotonic()+c['startup_timeout_s']
        health = Client(base, 2)
        while True:
            if proc.poll() is not None:
                raise RuntimeError('Server exited; inspect server.log')
            try:
                health.request('/health'); break
            except Exception:
                if time.monotonic() > deadline:
                    raise TimeoutError('Server startup timeout')
                time.sleep(1)
    except BaseException:
        stop(proc); log.close(); raise
    return proc, log

def port_free(port):
    import socket
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1', port)) == 0:
            raise RuntimeError('Port already occupied; choose a free port')

def calibrate(args):
    """Bmax: the KV token capacity the engine allocates for this model, GPU and
    mem_fraction_static when no --max-total-tokens cap is given (B0 flags)."""
    c = load_config(args.config)
    out = Path(args.out)
    if out.exists():
        raise FileExistsError(f'Refusing to overwrite {out}')
    folder = out.parent/(out.stem+'_server'); folder.mkdir(parents=True, exist_ok=False)
    base = f"http://127.0.0.1:{c['port']}"
    port_free(c['port'])
    argv = command(c, {'policy': 'B0', 'budget': None})
    (folder/'command.json').write_text(json.dumps(argv, indent=2))
    proc, log = start_server(c, argv, folder, base)
    try:
        info = Client(base, c['request_timeout_s']).request('/server_info')
    finally:
        stop(proc); log.close()
    (folder/'server_info.json').write_text(json.dumps(info, indent=2))
    vals = values_for(info, 'max_total_num_tokens')
    if not vals or len(set(vals)) != 1 or type(vals[0]) is not int:
        raise RuntimeError(f'Cannot read a unique max_total_num_tokens; got {vals}')
    result = {'bmax_tokens': vals[0], 'model_revision': c['model_revision'],
              'mem_fraction_static': c['mem_fraction_static'], 'context_length': c['context_length'],
              'gpu': gpu_memory_mib(), 'engine': c.get('sglang_commit')}
    out.write_text(json.dumps(result, indent=2)+'\n')
    return result

def stop(proc):
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL); proc.wait(timeout=10)

def run(args):
    c = load_config(args.config)
    # --traces A.json[,B.json,...]: one manifest per repeat (repeat r replays manifest r).
    ws = [read(p) for p in args.traces.split(',')]
    w = ws[0]
    if len(ws) > 1 and c['repeats'] != len(ws):
        raise ValueError(f'{len(ws)} seeded manifests need repeats={len(ws)}, config has {c["repeats"]}')
    wkey = ws if len(ws) > 1 else w   # what the run stores and digests
    if any(x['meta'].get('toy') for x in ws):
        raise ValueError('Toy tokenizer traces are CPU-only. Generate real token IDs first.')
    for key in ('model_path', 'model_revision', 'sglang_commit'):
        if 'EDIT_ME' in c[key]:
            raise ValueError('Set '+key+' in config before GPU execution')
    if not Path(c['model_path']).is_dir():
        raise ValueError('model_path must be an immutable local snapshot directory')
    if any(x['meta']['tokenizer_revision'] != c['model_revision'] or x['meta']['tokenizer'] != c['tokenizer_id'] for x in ws):
        raise ValueError('Trace tokenizer identity/revision does not match config')
    if AGENTCACHE & set(c['policies']) and 'EDIT_ME' in c['agentcache_patch_commit']:
        raise ValueError('A0/A1 require an implemented and pinned engine patch')
    audit = validate(w)
    if max(validate(x)['max_active_tokens'] for x in ws) + ENGINE_MARGIN > c['context_length']:
        raise ValueError('The context length cannot fit the largest active request')
    # resolve_budgets (inside plan) rejects caps smaller than the largest request.
    root = Path(args.out)
    resume = getattr(args, 'resume', False) and (root/'plan.json').exists()
    if resume:
        # Same config and manifest only; the stored plan fixes the cell order.
        same = lambda x: digest({k: v for k, v in x.items() if k != 'port'})  # port is per Slurm job
        if same(json.loads((root/'config.json').read_text())) != same(c):
            raise ValueError('Resume: config differs from the stored run config')
        if digest(json.loads((root/'trace_manifest.json').read_text())) != digest(wkey):
            raise ValueError('Resume: traces differ from the stored run manifest')
        specification = json.loads((root/'plan.json').read_text())
        if (root/'complete.json').exists():
            return {'status': 'ok', 'out': str(root), 'resumed': True}
    else:
        root.mkdir(parents=True, exist_ok=False)  # Never overwrite a prior run.
        specification = plan(c, w, ws[1:])
        (root/'plan.json').write_text(json.dumps(specification, indent=2))
        (root/'config.json').write_text(json.dumps(c, indent=2))
        (root/'trace_manifest.json').write_text(json.dumps(wkey, indent=2))
    help_run = subprocess.run([sys.executable,'-m','sglang.launch_server','--help'],
                              capture_output=True,text=True,timeout=120,env=server_env(c))
    if help_run.returncode:
        raise RuntimeError('Cannot import SGLang server: '+help_run.stderr[-2000:])
    (root/'server-help.txt').write_text(help_run.stdout)
    for cell in specification['cells']:
        for flag in command(c,cell):
            if flag.startswith('--') and flag not in help_run.stdout and flag not in PLUGIN_FLAGS:
                raise RuntimeError('Pinned engine does not advertise flag '+flag)
    if os.environ.get('AGENTCACHE_DRYRUN') == '1':
        # Pre-flight only (config, traces, budgets, plan, engine flags): no server, no GPU.
        return {'status': 'dryrun', 'out': str(root), 'cells': len(specification['cells']),
                'policies': sorted({x['policy'] for x in specification['cells']}),
                'budgets': sorted({x['budget'] for x in specification['cells']}),
                'commands': sorted({' '.join(command(c, x)[3:]) for x in specification['cells']})[:3]}
    env = {'python':sys.version, 'platform':platform.platform(), 'config_sha256':digest(c),
           'trace_sha256':digest(wkey), 'packages':{}}
    for pkg in ('sglang','torch','transformers'):
        try:
            env['packages'][pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            env['packages'][pkg] = None
    for label, cmd in [('nvidia_smi',['nvidia-smi']), ('pip_freeze',[sys.executable,'-m','pip','freeze'])]:
        try:
            r = subprocess.run(cmd,capture_output=True,text=True,timeout=30)
            env[label] = r.stdout or r.stderr
        except (OSError, subprocess.TimeoutExpired) as exc:
            env[label] = str(exc)
    (root/('environment.json' if not resume else f'environment_resume_{int(time.time())}.json')).write_text(
        json.dumps(env,indent=2))
    base = f"http://127.0.0.1:{c['port']}"
    client = Client(base,c['request_timeout_s'])
    # Do not attach to or terminate an unrelated server on this port.
    port_free(c['port'])
    logprobs = c.get('correctness_top_logprobs')  # E0 runs only: non-streamed, no TTFT
    deadline = getattr(args, 'deadline', None)
    # Checkpoints are per task: the cache is reset before every task, so a cell interrupted
    # between tasks resumes exactly (finished tasks kept, the partial one rerun).
    task_s, startup_s = [], [240.0]
    def need_task():
        return 1.25*max(task_s) if task_s else 600.0
    for idx, cell in enumerate(specification['cells']):
        name = f"{idx:03d}_{cell['policy']}_{cell['budget']}_r{cell['repeat']}"
        folder = root/name
        done = []
        if folder.exists():
            old = json.loads((folder/'status.json').read_text()) if (folder/'status.json').exists() else {}
            done = read_tasks_done(folder)
            task_s += [d['duration_s'] for d in done]
            if old.get('status') == 'ok':
                continue
            if not done or done[0].get('gpu') != gpu_name():
                # Nothing finished (or another GPU model): keep it for inspection, rerun from scratch.
                # Two levels down, so analysis globs ('*/events.jsonl') never read it.
                keep = root/'_interrupted'; keep.mkdir(exist_ok=True)
                k = 1
                while (keep/f'{name}.partial{k}').exists(): k += 1
                folder.rename(keep/f'{name}.partial{k}')
                done = []
        if deadline is not None and time.time() + max(startup_s) + need_task() > deadline:
            print(f'Deadline: {name} needs ~{max(startup_s)+need_task():.0f}s; stopping for resume', flush=True)
            return {'status': 'incomplete', 'out': str(root), 'next_cell': name}
        resumed = bool(done)
        if resumed:
            with (folder/'events.jsonl').open('r+b') as f:   # drop rows of the interrupted task
                f.truncate(done[-1]['events_bytes'])
            old_state = json.loads((folder/'status.json').read_text())
        else:
            folder.mkdir()
            old_state = {}
        cell_start = time.time()
        argv = command(c,cell)
        (folder/'command.json').write_text(json.dumps(argv,indent=2))
        state = {'status':'starting', **cell, 'gpu': gpu_name(),
                 'node': platform.node(), 'slurm_job_id': os.environ.get('SLURM_JOB_ID'),
                 'segments': old_state.get('segments', []) + [{'slurm_job_id': os.environ.get('SLURM_JOB_ID'),
                                                                'node': platform.node(), 'resumed_tasks': len(done)}]}
        (folder/'status.json').write_text(json.dumps(state))
        print('Starting', name, flush=True)
        proc = sampler = None
        server_log = None
        try:
            proc, server_log = start_server(c, argv, folder, base)
            info = client.request('/server_info')
            (folder/'server_info.json').write_text(json.dumps(info,indent=2))
            verify_server(info,c,cell)
            if cell['policy'] in AGENTCACHE:
                backend = values_for(info, 'radix_cache_backend')
                if not backend or any(b != 'agentcache' for b in backend):
                    raise RuntimeError(f'A0/A1 need --radix-cache-backend agentcache; server reports {backend}')
                state['agentcache_capabilities'] = capability(client,c, host_tier=cell['policy'] in HICACHE)
            wr = ws[cell['repeat']] if len(ws) > 1 else w   # this repeat's seeded manifest
            first = next(e for e in wr['traces'][0]['events'] if e['op']=='request')
            for _ in range(c['warmup_requests']):
                client.generate(first['input_ids'],first['max_new_tokens'])
            reset(client,cell['policy'])
            metrics_base = base if c.get('enable_metrics', True) else None
            if metrics_base:
                # Gauges may lag the reset; record, then audit in analysis (host tier must be empty).
                state['metrics_after_reset'] = scrape(base)
            sampler = Sampler(base, proc.pid, folder/'memory.jsonl', c.get('memory_sample_s', 0.5), append=resumed)
            sampler.start()
            # Same ordering seed for each policy/budget at the same repetition.
            traces = list(wr['traces'])
            random.Random(c['seed']+cell['repeat']).shuffle(traces)
            metadata = {**cell, 'run_id':name, 'kind':wr['meta']['kind'], 'split':wr['meta']['split'],
                        'manifest_sha256':digest(wr), 'model_revision':c['model_revision']}
            startup_s.append(time.time()-cell_start)
            finished = {d['task_id'] for d in done}
            with (folder/'events.jsonl').open('a' if resumed else 'w') as events, \
                 (folder/'tasks_done.jsonl').open('a' if resumed else 'w') as marks:
                for trace in traces:
                    if trace['task_id'] in finished:
                        continue
                    if deadline is not None and time.time() + need_task() > deadline:
                        raise Pause(trace['task_id'])
                    t0 = time.time()
                    reset(client,cell['policy'])
                    replay(client,trace,cell['policy'],name,metadata,events,
                           logprobs=logprobs, metrics_base=metrics_base)
                    events.flush()
                    d = {'task_id': trace['task_id'], 'duration_s': round(time.time()-t0, 1),
                         'events_bytes': (folder/'events.jsonl').stat().st_size, 'gpu': state['gpu'],
                         'slurm_job_id': os.environ.get('SLURM_JOB_ID')}
                    marks.write(json.dumps(d)+'\n'); marks.flush()
                    task_s.append(d['duration_s']); done.append(d)
            state['status']='ok'
            state['duration_s'] = round(sum(d['duration_s'] for d in done), 1)
        except Pause as p:
            state.update(status='partial', tasks_done=len(done), next_task=str(p))
            print(f'Deadline: {name} paused before task {p} ({len(done)} done); stopping for resume', flush=True)
            return {'status': 'incomplete', 'out': str(root), 'next_cell': name}
        except Exception as exc:
            state.update(status='error', error_class=type(exc).__name__,error=str(exc))
            raise
        finally:
            if sampler is not None:
                sampler.stop()
            if proc is not None:
                stop(proc)
            if server_log is not None:
                server_log.close()
            (folder/'status.json').write_text(json.dumps(state,indent=2))
        print('Completed', name, flush=True)
    (root/'complete.json').write_text(json.dumps({'cells': len(specification['cells']),
                                                  'finished_unix': time.time()})+'\n')
    return {'status':'ok','out':str(root)}
