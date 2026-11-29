import hashlib
import json
import random
from pathlib import Path

def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

def read(path):
    obj = json.loads(Path(path).read_text())
    validate(obj)
    return obj

def validate(obj):
    if obj.get('schema') != 1:
        raise ValueError('Expected schema=1')
    meta = obj['meta']
    if meta['kind'] not in ('synthetic_branching', 'synthetic_linear', 'real'):
        raise ValueError('Unknown workload kind')
    if meta['split'] not in ('dev', 'heldout'):
        raise ValueError('Unknown split')
    if not obj['traces']:
        raise ValueError('Empty dataset')
    ids = set()
    max_context = requests = switches = 0
    max_working_set = 0
    for trace in obj['traces']:
        max_working_set = max(max_working_set, working_set_tokens(trace))
        task = trace['task_id']
        if task in ids:
            raise ValueError('Duplicate task_id')
        ids.add(task)
        branches, closed = {}, set()
        seen_events = set()
        last_requested = None
        last_event_id = -1
        for e in trace['events']:
            eid, branch, op = e['id'], e['branch'], e['op']
            if type(eid) is not int or eid <= last_event_id:
                raise ValueError('Event IDs must be monotonically increasing nonnegative integers')
            last_event_id = eid
            if eid in seen_events or not set(e.get('depends_on', [])) <= seen_events:
                raise ValueError('Duplicate event or forward/missing dependency')
            seen_events.add(eid)
            tokens = e.get('input_ids', [])
            if any(type(t) is not int or t < 0 for t in tokens):
                raise ValueError('Token IDs must be nonnegative integers')
            if op in ('open', 'fork', 'request') and not tokens:
                raise ValueError('Missing exact token prefix')
            if op == 'open':
                if branch in branches or branch in closed:
                    raise ValueError('Branch ID reused')
                branches[branch] = {'tokens': tokens, 'state': 'active'}
            elif op == 'fork':
                if branch in branches or branch in closed or e['parent'] not in branches:
                    raise ValueError('Invalid fork handle')
                if branches[e['parent']]['tokens'][:len(tokens)] != tokens:
                    raise ValueError('Fork prefix mismatch')
                branches[branch] = {'tokens': tokens, 'state': 'active'}
            elif op == 'request':
                if branches[branch]['state'] != 'active':
                    raise ValueError('Resume suspended branch before requesting')
                old = branches[branch]['tokens']
                if tokens[:len(old)] != old:
                    raise ValueError('Request is not an append; use a fork checkpoint')
                branches[branch]['tokens'] = tokens
                n = e['max_new_tokens']
                if type(n) is not int or n < 1:
                    raise ValueError('Invalid output length')
                max_context = max(max_context, len(tokens) + n)
                requests += 1
                switches += last_requested is not None and branch != last_requested
                last_requested = branch
            elif op in ('suspend', 'resume'):
                branches[branch]['state'] = 'suspended' if op == 'suspend' else 'active'
            elif op == 'abandon':
                if branch not in closed:
                    branches.pop(branch)
                    closed.add(branch)
            else:
                raise ValueError('Unknown event: '+op)
        if branches:
            raise ValueError('Trace must explicitly close all live handles')
    return {'tasks': len(ids), 'requests': requests, 'branch_switches': switches,
            'max_active_tokens': max_context, 'max_task_working_set_tokens': max_working_set,
            'sha256': digest(obj)}

def working_set_tokens(trace):
    """Distinct KV slots one task can occupy if nothing is ever evicted.

    Prompt KV is counted once per distinct token prefix (a trie over all request
    prompts). Generated-token KV is inserted under the prompt it continues, so each
    distinct (prompt, output length) adds its output length once; greedy decoding
    regenerates the same continuation on a revisit. This is the natural scale for
    cache budgets: tasks are replayed serially and isolated by a cache reset.
    """
    trie, total, outputs = {}, 0, set()
    for e in trace['events']:
        if e['op'] != 'request':
            continue
        node = trie
        for t in e['input_ids']:
            if t not in node:
                node[t] = {}
                total += 1
            node = node[t]
        outputs.add((digest(e['input_ids']), e['max_new_tokens']))
    return total + sum(n for _, n in outputs)

def generate(args):
    if min(args.tasks, args.prefix, args.payload, args.branches, args.output_tokens) < 1:
        raise ValueError('Sizes must be positive')
    if args.toy:
        encode = lambda text: list(text.encode())
        tokenizer = 'toy-byte-ids-NOT-FOR-GPU'
        revision = None
    else:
        if not args.tokenizer or not args.revision:
            raise ValueError('Use --tokenizer and --revision (immutable model SHA), or --toy')
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(args.tokenizer, revision=args.revision)
        encode = lambda text: tok.encode(text, add_special_tokens=False)
        tokenizer, revision = args.tokenizer, args.revision
    def fill(text, count):
        t = encode(text)
        if not t:
            raise ValueError('Empty tokenization')
        return (t * (count // len(t)+1))[:count]
    traces = []
    for i in range(args.tasks):
        # Distinct task prefixes. Artificial strings are only a serving workload.
        prefix = encode(f'Task {args.seed}-{i}. ') + fill('Inspect the repository and repair the failing test. ', args.prefix)
        events = []
        def add(op, branch, **kw):
            j = len(events)
            events.append({'id': j, 'depends_on': [j-1] if j else [],
                           'op': op, 'branch': branch, **kw})
        add('open', 'root', input_ids=prefix)
        add('request', 'root', input_ids=prefix, max_new_tokens=args.output_tokens)
        if args.linear:
            current = list(prefix)
            for j in range(args.branches):
                current += encode(f'Attempt {j}: test failed. ') + fill('Traceback and diagnostic output. ', args.payload)
                add('request', 'root', input_ids=current[:], max_new_tokens=args.output_tokens)
            add('abandon', 'root')
        else:
            add('suspend', 'root')
            paths = {}
            for j in range(args.branches):
                b = f'child{j}'
                paths[b] = prefix + encode(f'Alternative {j}. ') + fill('Tool output: test failure details. ', args.payload)
                add('fork', b, parent='root', input_ids=prefix)
                add('request', b, input_ids=paths[b], max_new_tokens=args.output_tokens)
                add('suspend', b)
            # Revisit before closure. No future-aware signals are used by the runner.
            order = list(paths)
            random.Random(args.seed+i).shuffle(order)
            for b in order:
                add('resume', b)
                add('request', b, input_ids=paths[b], max_new_tokens=args.output_tokens)
                add('abandon', b)
            add('resume', 'root')
            add('request', 'root', input_ids=prefix, max_new_tokens=args.output_tokens)
            add('abandon', 'root')
        traces.append({'task_id': f'synthetic-{args.seed}-{i:03d}', 'events': events})
    result = {'schema': 1, 'meta': {'kind': 'synthetic_linear' if args.linear else 'synthetic_branching',
              'split': args.split, 'seed': args.seed, 'tokenizer': tokenizer,
              'tokenizer_revision': revision, 'toy': args.toy,
              'notes': 'Raw-token serving microbenchmark; not a live agent or task-quality evaluation.'},
              'traces': traces}
    validate(result)
    p = Path(args.out); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(result, indent=2)+'\n')
    return validate(result)


# ---------------------------------------------------------------------------
# Final-report workload generators (E2 sensitivity, E4 robustness, real traces).
# The midterm generator above is intentionally left unchanged so that the
# completed B0/B1/NC manifests remain reproducible from the same arguments.
# ---------------------------------------------------------------------------

def _encoder(toy, tokenizer_id=None, revision=None):
    if toy:
        return (lambda text: list(text.encode())), 'toy-byte-ids-NOT-FOR-GPU', None, None
    if not tokenizer_id or not revision:
        raise ValueError('Use --tokenizer and --revision (immutable model SHA), or --toy')
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(tokenizer_id, revision=revision)
    return (lambda text: tok.encode(text, add_special_tokens=False)), tokenizer_id, revision, tok

def _filler(encode):
    def fill(text, count):
        t = encode(text)
        if not t:
            raise ValueError('Empty tokenization')
        return (t * (count // len(t) + 1))[:count]
    return fill

def tree_trace(task_id, prefix, encode, fill, branching, depth, payload, output_tokens, revisit, rng):
    """One synthetic search tree: depth-first exploration with backtracking.

    Every explored node forks from its parent's full checkpoint and adds one tool
    observation of `payload` tokens. After a node's subtree is explored the
    controller decides, at that moment, whether the node may be revisited
    (probability `revisit`: suspend now, revisit after its siblings) or is dead
    (abandon now). Abandon events are emitted when the decision is taken, never
    from knowledge of future accesses.
    """
    events = []
    def add(op, branch, **kw):
        j = len(events)
        events.append({'id': j, 'depends_on': [j - 1] if j else [], 'op': op, 'branch': branch, **kw})
    add('open', 'root', input_ids=prefix)
    add('request', 'root', input_ids=prefix, max_new_tokens=output_tokens)
    add('suspend', 'root')
    def explore(parent, parent_path, level):
        pending = []
        for j in range(branching):
            name = f'b{j}' if parent == 'root' else f'{parent}.{j}'
            path = parent_path + encode(f'Alternative {name}. ') + fill('Tool output: test failure details. ', payload)
            add('fork', name, parent=parent, input_ids=parent_path)
            add('request', name, input_ids=path, max_new_tokens=output_tokens)
            add('suspend', name)
            if level + 1 < depth:
                explore(name, path, level + 1)
            if rng.random() < revisit:
                pending.append((name, path))
            else:
                add('abandon', name)
        rng.shuffle(pending)
        for name, path in pending:
            add('resume', name)
            add('request', name, input_ids=path, max_new_tokens=output_tokens)
            add('abandon', name)
    explore('root', list(prefix), 0)
    add('resume', 'root')
    add('request', 'root', input_ids=prefix, max_new_tokens=output_tokens)
    add('abandon', 'root')
    return {'task_id': task_id, 'events': events}

def tree_shape(branching, depth):
    nodes = sum(branching ** level for level in range(1, depth + 1))
    return {'explored_nodes': nodes, 'deepest_path_payloads': depth}

def generate_tree(args):
    """Parameterized branching workload (E2). branching=1 is a degenerate chain."""
    for key in ('tasks', 'prefix', 'payload', 'branching', 'depth', 'output_tokens'):
        if getattr(args, key) < 1:
            raise ValueError(key + ' must be positive')
    if not 0 <= args.revisit <= 1:
        raise ValueError('revisit must be in [0, 1]')
    encode, tokenizer, revision, _ = _encoder(args.toy, args.tokenizer, args.revision)
    fill = _filler(encode)
    traces = []
    for i in range(args.tasks):
        rng = random.Random(f'{args.seed}-{i}')
        prefix = encode(f'Task {args.seed}-{i}. ') + fill('Inspect the repository and repair the failing test. ', args.prefix)
        traces.append(tree_trace(f'tree-{args.seed}-{i:03d}', prefix, encode, fill, args.branching,
                                 args.depth, args.payload, args.output_tokens, args.revisit, rng))
    params = {k: getattr(args, k) for k in ('tasks', 'prefix', 'payload', 'branching', 'depth',
                                            'output_tokens', 'revisit', 'seed')}
    result = {'schema': 1, 'meta': {'kind': 'synthetic_branching', 'split': args.split, 'seed': args.seed,
              'tokenizer': tokenizer, 'tokenizer_revision': revision, 'toy': args.toy,
              'generator': 'tree-v1', 'params': params, 'shape': tree_shape(args.branching, args.depth),
              'notes': 'Raw-token search-tree microbenchmark; not a live agent or task-quality evaluation.'},
              'traces': traces}
    audit = validate(result)
    _write_new(args.out, result)
    return audit

def _write_new(path, obj):
    p = Path(path)
    if p.exists():
        raise FileExistsError(f'Refusing to overwrite {p}')
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2) + '\n')

def sweep_points(spec):
    """One-factor-at-a-time grid: the base point plus each axis value in turn."""
    base = spec['base']
    points, seen = [], set()
    def push(name, params):
        key = json.dumps(params, sort_keys=True)
        if key not in seen:
            seen.add(key)
            points.append((name, params))
    push('base', dict(base))
    for axis, values in spec['axes'].items():
        if axis not in base:
            raise ValueError('Sweep axis not in base: ' + axis)
        for v in values:
            push(f'{axis}_{v}', dict(base, **{axis: v}))
    return points

def generate_sweep(args):
    spec = json.loads(Path(args.spec).read_text())
    out_dir = Path(args.out_dir)
    index = []
    for name, params in sweep_points(spec):
        ns = argparse_namespace(**params, toy=args.toy, tokenizer=args.tokenizer, revision=args.revision,
                                split=spec.get('split', 'heldout'), out=str(out_dir / f'{name}.json'))
        audit = generate_tree(ns)
        index.append({'name': name, 'params': params, 'file': f'{name}.json', **audit})
    if spec.get('linear_control'):
        lc = spec['linear_control']
        ns = argparse_namespace(tasks=lc['tasks'], prefix=lc['prefix'], payload=lc['payload'],
                                branches=lc['appends'], output_tokens=lc['output_tokens'], seed=lc['seed'],
                                linear=True, toy=args.toy, tokenizer=args.tokenizer, revision=args.revision,
                                split=spec.get('split', 'heldout'), out=str(out_dir / 'linear_control.json'))
        index.append({'name': 'linear_control', 'params': lc, 'file': 'linear_control.json', **generate(ns)})
    _write_new(out_dir / 'index.json', {'spec': spec, 'manifests': index})
    return {'out_dir': str(out_dir), 'manifests': len(index),
            'total_requests_per_cell_sum': sum(x['requests'] for x in index)}

def argparse_namespace(**kw):
    import argparse
    return argparse.Namespace(**kw)

def perturb(args):
    """E4: deliver only some close events on time.

    A fraction `drop` of non-final abandon events is withheld until task end
    (equivalent to a missing close, since every task ends with cleanup and a cache
    reset). Of the remaining ones, a fraction `delay` is postponed by `lag` events.
    Prompts, request order and output lengths are unchanged, so outputs must not
    change; only reclamation timing may.
    """
    src = read(args.traces)
    if not (0 <= args.drop <= 1 and 0 <= args.delay <= 1 and args.lag >= 1):
        raise ValueError('drop/delay in [0,1], lag >= 1')
    out = json.loads(json.dumps(src))
    stats = {'abandons': 0, 'withheld': 0, 'delayed': 0}
    for trace in out['traces']:
        rng = random.Random(f'{args.seed}-{trace["task_id"]}')
        events = trace['events']
        # The task's last close (root in tree traces, the live handle in converted traces) stays last.
        final = max(i for i, e in enumerate(events) if e['op'] == 'abandon')
        keep, tail, delayed = [], [], []
        for i, e in enumerate(events):
            if e['op'] == 'abandon' and i != final:
                stats['abandons'] += 1
                r = rng.random()
                if r < args.drop:
                    tail.append(e); stats['withheld'] += 1; continue
                if rng.random() < args.delay:
                    delayed.append([args.lag, e]); stats['delayed'] += 1; continue
            if i == final:
                keep.extend(d[1] for d in delayed); delayed = []
                keep.extend(tail)
            keep.append(e)
            for d in delayed:
                d[0] -= 1
            keep.extend(d[1] for d in delayed if d[0] <= 0)
            delayed = [d for d in delayed if d[0] > 0]
        for j, e in enumerate(keep):
            e['id'] = j
            e['depends_on'] = [j - 1] if j else []
        trace['events'] = keep
    out['meta'] = dict(out['meta'], perturbation={'drop': args.drop, 'delay': args.delay, 'lag': args.lag,
                       'seed': args.seed, 'source_sha256': digest(src), **stats})
    audit = validate(out)
    if [[e.get('input_ids') for e in t['events'] if e['op'] == 'request'] for t in out['traces']] != \
       [[e.get('input_ids') for e in t['events'] if e['op'] == 'request'] for t in src['traces']]:
        raise AssertionError('Perturbation changed request prompts')
    _write_new(args.out, out)
    return {**audit, **stats}

def _toy_encode(text):
    return list(text.encode())

def toy_template(msgs):
    """CPU-only stand-in for a chat template (byte ids)."""
    return _toy_encode(''.join(f'<{m["role"]}>{m["content"]}</{m["role"]}>' for m in msgs) + '<assistant>')

def convert_messages(args):
    """Convert recorded chat trajectories into an append-only replay manifest.

    Input: JSON list (or JSONL) of {"task_id", "messages": [{"role","content"},...],
    optional "source"}. Each assistant turn becomes one request whose prompt is the
    chat-templated history before it and whose output length is the recorded
    assistant length. A failed test is NOT a branch. When the tokenized history is
    not an extension of the previous prompt (chat-template re-serialization), the
    trace forks a new handle at the longest common prefix and labels the event
    'serialization_rewrite'; tokens are never dropped to force a hit.
    """
    raw = Path(args.input).read_text()
    items = [json.loads(l) for l in raw.splitlines() if l.strip()] if args.input.endswith('.jsonl') else json.loads(raw)
    if args.toy:
        encode, template = _toy_encode, toy_template
        tokenizer, revision, template_hash = 'toy-byte-ids-NOT-FOR-GPU', None, digest('toy-template')
    else:
        encode, tokenizer, revision, tok = _encoder(False, args.tokenizer, args.revision)
        def template(msgs):
            ids = tok.apply_chat_template([{'role': m['role'], 'content': m['content']} for m in msgs],
                                          add_generation_prompt=True, tokenize=True)
            # Newer transformers return a BatchEncoding (a UserDict, not a dict subclass).
            if hasattr(ids, 'keys'):
                ids = ids['input_ids']
            return [int(t) for t in ids]
        template_hash = digest(tok.chat_template or '')
    traces, stats = [], {'trajectories': 0, 'requests': 0, 'rewrites': 0, 'truncated': 0}
    for item in items:
        msgs = item['messages']
        events, branch, n = [], 'root', 0
        def add(op, b, **kw):
            j = len(events)
            events.append({'id': j, 'depends_on': [j - 1] if j else [], 'op': op, 'branch': b, **kw})
        last = None
        for i, m in enumerate(msgs):
            if m['role'] != 'assistant' or i == 0:
                continue
            prompt = template(msgs[:i])
            out_len = max(1, min(len(encode(m['content'])), args.max_new_tokens))
            if len(prompt) + out_len > args.context_length:
                stats['truncated'] += 1
                break
            if last is None:
                add('open', branch, input_ids=prompt)
            elif prompt[:len(last)] != last:
                common = 0
                while common < min(len(last), len(prompt)) and last[common] == prompt[common]:
                    common += 1
                if common == 0:
                    raise ValueError(f'{item["task_id"]}: rewritten prompt shares no prefix')
                n += 1
                new = f'rewrite{n}'
                add('fork', new, parent=branch, input_ids=prompt[:common], label='serialization_rewrite')
                add('abandon', branch, label='serialization_rewrite')
                branch = new
                stats['rewrites'] += 1
            add('request', branch, input_ids=prompt, max_new_tokens=out_len)
            stats['requests'] += 1
            last = prompt
        if last is None:
            continue
        add('abandon', branch)
        traces.append({'task_id': item['task_id'], 'events': events, 'source': item.get('source')})
        stats['trajectories'] += 1
    if not traces:
        raise ValueError('No convertible trajectories')
    result = {'schema': 1, 'meta': {'kind': 'real', 'split': args.split, 'tokenizer': tokenizer,
              'tokenizer_revision': revision, 'toy': args.toy, 'source': args.source,
              'source_sha256': hashlib.sha256(raw.encode()).hexdigest(), 'agent_commit': args.agent_commit,
              'chat_template_sha256': template_hash, 'conversion': stats,
              'notes': 'Append-only replay of recorded trajectories; recorded output lengths, ignore_eos.'},
              'traces': traces}
    audit = validate(result)
    _write_new(args.out, result)
    return {**audit, **stats}
