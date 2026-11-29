"""CPU tests for the final-protocol extensions: E2 tree/sweep workloads, E4
perturbation, real-trajectory conversion, budget resolution, HiCache policies,
engine metrics, tier accounting and the logprob correctness check."""
import argparse
import json
import tempfile
import threading
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from agentcache import traces, runner, analysis
from agentcache.http import Client, tiers

def tree_args(out, **kw):
    base = dict(tasks=2, prefix=8, payload=6, branching=2, depth=2, output_tokens=2, seed=1,
                revisit=0.5, toy=True, tokenizer=None, revision=None, split='dev', out=str(out))
    return argparse.Namespace(**{**base, **kw})

class TreeWorkload(unittest.TestCase):
    def test_shape_and_validation(self):
        with tempfile.TemporaryDirectory() as d:
            for b, depth in [(1, 1), (2, 2), (3, 2)]:
                audit = traces.generate_tree(tree_args(Path(d)/f'{b}_{depth}.json', branching=b, depth=depth))
                w = traces.read(Path(d)/f'{b}_{depth}.json')
                forks = [e for t in w['traces'] for e in t['events'] if e['op'] == 'fork']
                self.assertEqual(len(forks), 2*traces.tree_shape(b, depth)['explored_nodes'])
                self.assertEqual(audit['tasks'], 2)
    def test_revisit_extremes(self):
        with tempfile.TemporaryDirectory() as d:
            none = traces.generate_tree(tree_args(Path(d)/'a.json', revisit=0.0))
            full = traces.generate_tree(tree_args(Path(d)/'b.json', revisit=1.0))
            # Every revisit adds exactly one request per explored node.
            self.assertEqual(full['requests'] - none['requests'], 2*traces.tree_shape(2, 2)['explored_nodes'])
            w = traces.read(Path(d)/'a.json')
            self.assertFalse([e for t in w['traces'] for e in t['events'] if e['op'] == 'resume' and e['branch'] != 'root'])
    def test_refuses_overwrite_and_bad_params(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'x.json'; traces.generate_tree(tree_args(p))
            with self.assertRaises(FileExistsError): traces.generate_tree(tree_args(p))
            with self.assertRaises(ValueError): traces.generate_tree(tree_args(Path(d)/'y.json', revisit=1.5))
            with self.assertRaises(ValueError): traces.generate_tree(tree_args(Path(d)/'z.json', depth=0))
    def test_deterministic(self):
        with tempfile.TemporaryDirectory() as d:
            traces.generate_tree(tree_args(Path(d)/'a.json')); traces.generate_tree(tree_args(Path(d)/'b.json'))
            self.assertEqual((Path(d)/'a.json').read_text(), (Path(d)/'b.json').read_text())

class WorkingSet(unittest.TestCase):
    def test_trie_and_outputs(self):
        t = {'events': [{'op': 'request', 'input_ids': [1, 2, 3], 'max_new_tokens': 2},
                        {'op': 'request', 'input_ids': [1, 2, 4], 'max_new_tokens': 2},
                        {'op': 'request', 'input_ids': [1, 2, 3], 'max_new_tokens': 2},
                        {'op': 'abandon'}]}
        # Prompt trie: 1,2,3,4 = 4 slots; two distinct continuations of 2 tokens.
        self.assertEqual(traces.working_set_tokens(t), 4 + 4)

class Sweep(unittest.TestCase):
    def test_one_factor_points_and_index(self):
        spec = {'base': {'tasks': 1, 'prefix': 8, 'payload': 4, 'branching': 2, 'depth': 1,
                         'output_tokens': 2, 'revisit': 1.0, 'seed': 3},
                'axes': {'branching': [1, 2, 4], 'revisit': [0.0]},
                'linear_control': {'tasks': 1, 'prefix': 8, 'payload': 4, 'appends': 2, 'output_tokens': 2, 'seed': 3}}
        names = [n for n, _ in traces.sweep_points(spec)]
        self.assertEqual(names, ['base', 'branching_1', 'branching_4', 'revisit_0.0'])  # duplicate of base dropped
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'spec.json').write_text(json.dumps(spec))
            r = traces.generate_sweep(argparse.Namespace(spec=str(Path(d)/'spec.json'), out_dir=str(Path(d)/'out'),
                                                         toy=True, tokenizer=None, revision=None))
            self.assertEqual(r['manifests'], 5)
            index = json.loads((Path(d)/'out'/'index.json').read_text())
            self.assertEqual(index['manifests'][-1]['branch_switches'], 0)
        with self.assertRaises(ValueError):
            traces.sweep_points({'base': {'depth': 1}, 'axes': {'payload': [1]}})

class Perturbation(unittest.TestCase):
    def run_perturb(self, d, src, **kw):
        a = dict(traces=str(src), out=str(Path(d)/f'p{len(list(Path(d).iterdir()))}.json'),
                 drop=0.5, delay=0.5, lag=3, seed=7)
        a.update(kw)
        return traces.perturb(argparse.Namespace(**a)), traces.read(a['out'])
    def test_prompts_unchanged_and_closes_kept(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d)/'src.json'; traces.generate_tree(tree_args(src, revisit=0.3))
            w0 = traces.read(src)
            stats, w = self.run_perturb(d, src)
            self.assertGreater(stats['withheld'] + stats['delayed'], 0)
            for a, b in zip(w0['traces'], w['traces']):
                req = lambda t: [(e['branch'], e['input_ids']) for e in t['events'] if e['op'] == 'request']
                self.assertEqual(req(a), req(b))
                closes = lambda t: sorted(e['branch'] for e in t['events'] if e['op'] == 'abandon')
                self.assertEqual(closes(a), closes(b))
                self.assertEqual(b['events'][-1], {**b['events'][-1], 'op': 'abandon', 'branch': 'root'})
    def test_drop_all_moves_every_close_to_the_end(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d)/'src.json'; traces.generate_tree(tree_args(src, revisit=0.0))
            stats, w = self.run_perturb(d, src, drop=1.0, delay=0.0)
            self.assertEqual(stats['withheld'], stats['abandons'])
            for t in w['traces']:
                ops = [e['op'] for e in t['events']]
                first_abandon = ops.index('abandon')
                self.assertTrue(all(o == 'abandon' for o in ops[first_abandon:]))
    def test_identity(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d)/'src.json'; traces.generate_tree(tree_args(src))
            _, w = self.run_perturb(d, src, drop=0.0, delay=0.0)
            self.assertEqual(w['traces'], traces.read(src)['traces'])

class ConvertMessages(unittest.TestCase):
    def convert(self, d, items, **kw):
        p = Path(d)/'in.json'; p.write_text(json.dumps(items))
        a = dict(input=str(p), out=str(Path(d)/'out.json'), source='unit', agent_commit=None, toy=True,
                 tokenizer=None, revision=None, max_new_tokens=16, context_length=4096, split='heldout')
        a.update(kw)
        return traces.convert_messages(argparse.Namespace(**a)), traces.read(a['out'])
    def test_append_only(self):
        msgs = [{'role': 'system', 'content': 'fix it'}, {'role': 'user', 'content': 'go'},
                {'role': 'assistant', 'content': 'run tests'}, {'role': 'tool', 'content': 'FAIL x'},
                {'role': 'assistant', 'content': 'patch'}]
        with tempfile.TemporaryDirectory() as d:
            stats, w = self.convert(d, [{'task_id': 't1', 'messages': msgs}])
            self.assertEqual((stats['requests'], stats['rewrites']), (2, 0))
            self.assertEqual(w['meta']['kind'], 'real')
            reqs = [e for e in w['traces'][0]['events'] if e['op'] == 'request']
            self.assertEqual(reqs[0]['input_ids'], reqs[1]['input_ids'][:len(reqs[0]['input_ids'])])
            self.assertEqual(reqs[0]['max_new_tokens'], len('run tests'))
            self.assertEqual(stats['branch_switches'], 0)
    def test_rewrite_forks_at_common_prefix(self):
        # A template that re-serializes history (here: drops earlier assistant turns, as
        # reasoning-stripping templates do) makes the next prompt not extend the last one.
        def stripping(msgs):
            last = max(i for i, m in enumerate(msgs) if m['role'] != 'assistant')
            kept = [m for i, m in enumerate(msgs) if m['role'] != 'assistant' or i > last]
            return traces._toy_encode(''.join(f'<{m["role"]}>{m["content"]}' for m in kept) + '<a>')
        msgs = [{'role': 'user', 'content': 'go'}, {'role': 'assistant', 'content': 'think a'},
                {'role': 'tool', 'content': 'FAIL'}, {'role': 'assistant', 'content': 'think b'},
                {'role': 'tool', 'content': 'PASS'}, {'role': 'assistant', 'content': 'done'}]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(traces, 'toy_template', stripping):
            stats, w = self.convert(d, [{'task_id': 't', 'messages': msgs}])
        self.assertEqual(stats['requests'], 3)
        ev = w['traces'][0]['events']
        # "<user>go<a>" -> "<user>go<tool>FAIL<a>" is not an extension: the old prompt ends in "<a>".
        self.assertEqual(stats['rewrites'], 2)
        forks = [e for e in ev if e['op'] == 'fork']
        self.assertTrue(all(e['label'] == 'serialization_rewrite' for e in forks))
        self.assertEqual(ev[-1]['op'], 'abandon')
        self.assertEqual(ev[-1]['branch'], 'rewrite2')
        # Perturbing a converted trace keeps its last close last (it is not 'root').
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'w.json').write_text(json.dumps(w))
            r = traces.perturb(argparse.Namespace(traces=str(Path(d)/'w.json'), out=str(Path(d)/'p.json'),
                                                  drop=1.0, delay=0.0, lag=1, seed=1))
            self.assertEqual(r['withheld'], 2)
    def test_truncation_and_empty(self):
        msgs = [{'role': 'user', 'content': 'x'*100}, {'role': 'assistant', 'content': 'y'}]
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                self.convert(d, [{'task_id': 't', 'messages': msgs}], context_length=50)

def config(d, **kw):
    c = {'model_path': '/m', 'model_revision': 'rev', 'tokenizer_id': 'tok', 'sglang_commit': 's',
         'agentcache_patch_commit': 'p', 'dtype': 'bfloat16', 'context_length': 4096,
         'mem_fraction_static': 0.8, 'budgets': [100], 'policies': ['B0'], 'repeats': 1, 'seed': 1,
         'port': 30000, 'startup_timeout_s': 1, 'request_timeout_s': 1, 'warmup_requests': 0}
    c.update(kw)
    c = {k: v for k, v in c.items() if v is not None}
    p = Path(d)/'c.json'; p.write_text(json.dumps(c))
    return runner.load_config(p)

class Budgets(unittest.TestCase):
    audit = {'max_active_tokens': 60, 'max_task_working_set_tokens': 400}
    def test_working_set_fractions_round_to_page(self):
        with tempfile.TemporaryDirectory() as d:
            c = config(d, budgets=None, budget_fractions=[0.25, 0.5, 1.0], budget_basis='working_set', page_size=16)
            cells = runner.resolve_budgets(c, self.audit)
            self.assertEqual([x['budget'] for x in cells], [112, 208, 400])
            self.assertEqual({x['budget_basis'] for x in cells}, {'working_set'})
    def test_infeasible_budget_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            c = config(d, budgets=None, budget_fractions=[0.1], budget_basis='working_set')
            with self.assertRaises(ValueError): runner.resolve_budgets(c, self.audit)
    def test_budget_floor_raises_to_largest_request(self):
        # Linear/low-branching workloads: working set ~ one request, so 0.1 would be infeasible.
        with tempfile.TemporaryDirectory() as d:
            c = config(d, budgets=None, budget_fractions=[0.05, 0.1, 1.0], budget_basis='working_set',
                       budget_floor='largest_request')
            cells = runner.resolve_budgets(c, self.audit)
            self.assertEqual([x['budget'] for x in cells], [68, 400])  # 0.05 and 0.1 both -> 60 + margin, deduped
            self.assertEqual([x['budget_clamped'] for x in cells], [True, False])
            self.assertEqual(cells[0]['effective_fraction'], 0.17)
    def test_bmax_basis_checks_calibration(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'bmax.json').write_text(json.dumps({'bmax_tokens': 1000, 'model_revision': 'rev',
                                                         'mem_fraction_static': 0.8}))
            c = config(d, budgets=None, budget_fractions=[0.5], budget_basis='bmax', bmax_file=str(Path(d)/'bmax.json'))
            self.assertEqual(runner.resolve_budgets(c, self.audit)[0]['budget'], 500)
            c['mem_fraction_static'] = 0.7
            with self.assertRaises(ValueError): runner.resolve_budgets(c, self.audit)
    def test_config_validation(self):
        with tempfile.TemporaryDirectory() as d:
            for bad in [dict(budget_fractions=[0.5]), dict(budget_fractions=[1.5], budget_basis='bmax'),
                        dict(policies=['B9']), dict(hicache_ratio=1.0), dict(repeats=0),
                        dict(extra_server_args=['--hicache-ratio=3'])]:
                with self.assertRaises(ValueError, msg=str(bad)): config(d, **bad)
    def test_plan_reports_cost(self):
        with tempfile.TemporaryDirectory() as d:
            traces.generate_tree(tree_args(Path(d)/'t.json'))
            w = traces.read(Path(d)/'t.json')
            c = config(d, budgets=[4096], policies=['B0', 'B2'], repeats=2)
            p = runner.plan(c, w)
            self.assertEqual(p['cost']['cells'], 4)
            self.assertEqual(p['cost']['generated_tokens_total'], 4*2*p['audit']['requests'])

class Commands(unittest.TestCase):
    def argv(self, policy, **kw):
        with tempfile.TemporaryDirectory() as d:
            c = config(d, policies=[policy], **kw)
        return c, runner.command(c, {'policy': policy, 'budget': 100})
    def test_policy_flags(self):
        expect = {'NC': ({'--disable-radix-cache'}, {'--enable-hierarchical-cache', '--enable-session-radix-cache'}),
                  'B0': (set(), {'--disable-radix-cache', '--enable-hierarchical-cache', '--enable-session-radix-cache'}),
                  'B1': ({'--enable-session-radix-cache'}, {'--enable-hierarchical-cache'}),
                  'B2': ({'--enable-hierarchical-cache'}, {'--enable-session-radix-cache'}),
                  'B3': ({'--enable-hierarchical-cache', '--enable-session-radix-cache'}, set()),
                  'A1': ({'--enable-hierarchical-cache'}, {'--enable-session-radix-cache'})}
        for policy, (present, absent) in expect.items():
            _, argv = self.argv(policy)
            self.assertTrue(present <= set(argv), policy); self.assertFalse(absent & set(argv), policy)
            self.assertIn('--enable-metrics', argv)
        c, argv = self.argv('B2', hicache_ratio=3, hicache_write_policy='write_back')
        self.assertEqual(argv[argv.index('--hicache-ratio')+1], '3')
        self.assertEqual(argv[argv.index('--hicache-write-policy')+1], 'write_back')
        _, argv = self.argv('A1', agentcache_server_args=['--agentcache-x'])
        self.assertIn('--agentcache-x', argv)
    def test_calibration_has_no_cap(self):
        c, _ = self.argv('B0')
        self.assertNotIn('--max-total-tokens', runner.command(c, {'policy': 'B0', 'budget': None}))

class VerifyServer(unittest.TestCase):
    info = {'max_total_num_tokens': 100, 'disable_radix_cache': False, 'enable_session_radix_cache': False,
            'enable_hierarchical_cache': True, 'hicache_ratio': 2, 'hicache_write_policy': 'write_through',
            'hicache_io_backend': 'kernel'}
    c = dict(runner.HICACHE_DEFAULTS)
    def test_hicache_checked(self):
        runner.verify_server(self.info, self.c, {'policy': 'B2', 'budget': 100})
        for field, value in [('enable_hierarchical_cache', False), ('hicache_ratio', 3.0),
                             ('hicache_io_backend', 'direct')]:
            with self.assertRaises(RuntimeError, msg=field):
                runner.verify_server({**self.info, field: value}, self.c, {'policy': 'B2', 'budget': 100})
    def test_hicache_must_be_off_for_b0(self):
        with self.assertRaises(RuntimeError):
            runner.verify_server(self.info, self.c, {'policy': 'B0', 'budget': 100})
        runner.verify_server({**self.info, 'enable_hierarchical_cache': False}, self.c, {'policy': 'B0', 'budget': 100})
    def test_b3_needs_session(self):
        with self.assertRaises(RuntimeError):
            runner.verify_server(self.info, self.c, {'policy': 'B3', 'budget': 100})
        runner.verify_server({**self.info, 'enable_session_radix_cache': True}, self.c, {'policy': 'B3', 'budget': 100})

class Metrics(unittest.TestCase):
    def test_parse(self):
        text = ('# HELP sglang:token_usage x\n# TYPE sglang:token_usage gauge\n'
                'sglang:token_usage{model_name="m",tp_rank="0"} 0.5\n'
                'sglang:hicache_host_used_tokens{model_name="m"} 12\n'
                'sglang:hicache_host_used_tokens{model_name="m",extra="1"} 3\n'
                'sglang:unrelated 9\nsglang:evicted_tokens_total{a="b"} NaN-bad\n')
        self.assertEqual(runner.parse_metrics(text), {'sglang:token_usage': 0.5,
                                                      'sglang:hicache_host_used_tokens': 15.0})
    def test_scrape_failure_is_unknown(self):
        self.assertIn('error', runner.scrape('http://127.0.0.1:9', timeout=0.2))
    def test_tiers(self):
        t = tiers({'cached_tokens': 10, 'cached_tokens_details': {'device': 6, 'host': 4}})
        self.assertEqual((t['cached_device_tokens'], t['cached_host_tokens']), (6, 4))
        self.assertIsNone(tiers({'cached_tokens': 3})['cached_host_tokens'])

class LogprobHandler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        n = body['sampling_params']['max_new_tokens']
        assert body['stream'] is False and body['return_logprob'] is True
        out = {'text': 'x'*n, 'output_ids': list(range(n)),
               'meta_info': {'prompt_tokens': len(body['input_ids']), 'completion_tokens': n, 'cached_tokens': 1,
                             'cached_tokens_details': {'device': 1, 'host': 0},
                             'output_token_logprobs': [[-0.1*i, i, None] for i in range(n)],
                             'output_top_logprobs': [[[-0.1*i, i, None]] for i in range(n)]}}
        raw = json.dumps(out).encode()
        self.send_response(200); self.send_header('Content-Length', str(len(raw))); self.end_headers()
        self.wfile.write(raw)

class LogprobClient(unittest.TestCase):
    def test_non_streamed_logprobs(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), LogprobHandler)
        th = threading.Thread(target=server.serve_forever, daemon=True); th.start()
        try:
            r = Client(f'http://127.0.0.1:{server.server_port}', 5).generate([1, 2, 3], 3, logprobs=1)
        finally:
            server.shutdown(); server.server_close(); th.join()
        self.assertIsNone(r['ttft_ms'])
        self.assertEqual(r['output_token_logprobs'], [0.0, -0.1, -0.2])
        self.assertEqual(r['cached_device_tokens'], 1)

def write_run(root, policy, rows, budget=100, memory=None, repeat=0):
    folder = Path(root)/f'{policy}_{budget}_{repeat}'; folder.mkdir(parents=True)
    cell = {'policy': policy, 'budget': budget, 'repeat': repeat}
    (folder/'status.json').write_text(json.dumps({**cell, 'status': 'ok'}))
    base = {**cell, 'manifest_sha256': 'm', 'model_revision': 'rev', 'kind': 'synthetic_branching', 'task_id': 't'}
    (folder/'events.jsonl').write_text('\n'.join(json.dumps({**base, **r}) for r in rows))
    if memory is not None:
        (folder/'memory.jsonl').write_text('\n'.join(json.dumps(m) for m in memory))
    return cell

class Analysis(unittest.TestCase):
    def test_tier_ratios(self):
        ok = [{'prompt_tokens': 10, 'cached_tokens': 6, 'cached_device_tokens': 4, 'cached_host_tokens': 2},
              {'prompt_tokens': 10, 'cached_tokens': 0, 'cached_device_tokens': 0, 'cached_host_tokens': 0}]
        r = analysis.tier_ratios('B2', ok)
        self.assertEqual((r['HG_over_P'], r['HC_over_P'], r['R_over_P']), (0.2, 0.1, 0.7))
        # Without host tier native hits are device hits; with HiCache missing details stay unknown.
        plain = [{'prompt_tokens': 10, 'cached_tokens': 5}]
        self.assertEqual(analysis.tier_ratios('B0', plain)['HC_over_P'], 0)
        self.assertIsNone(analysis.tier_ratios('B2', plain)['HC_over_P'])
        self.assertEqual(analysis.tier_ratios('B2', plain)['R_over_P'], 0.5)
        # A miss has no details in SGLang 0.5.23; it must count as zero hits, not unknown.
        miss = [{'prompt_tokens': 10, 'cached_tokens': 0}, ok[0]]
        self.assertEqual(analysis.tier_ratios('B2', miss)['HC_over_P'], 0.1)
    def test_memory_profile_and_summary_columns(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)/'runs'
            rows = [{'type': 'request', 'status': 'ok', 'ttft_ms': 2, 'is_switch': True, 'prompt_tokens': 10,
                     'cached_tokens': 6, 'cached_device_tokens': 4, 'cached_host_tokens': 2, 'event_id': 0,
                     'prompt_sha256': 'p'},
                    {'type': 'trace', 'status': 'ok', 'trace_wall_ms': 5}]
            mem = [{'gpu_mem_used_mib': 100, 'server_rss_kib': 2048, 'metrics': {'sglang:hicache_host_used_tokens': 7}},
                   {'gpu_mem_used_mib': 150, 'server_rss_kib': None, 'metrics': {'error': 'URLError'}}]
            cell = write_run(root, 'B2', rows, memory=mem)
            (root/'config.json').write_text(json.dumps({'repeats': 1}))
            (root/'plan.json').write_text(json.dumps({'cells': [cell]}))
            prof = analysis.memory_profile(root)[('B2', 100)]
            self.assertEqual((prof['peak_gpu_mem_used_mib'], prof['peak_server_rss_mib'],
                              prof['peak_hicache_host_used_tokens']), (150, 2.0, 7))
            res = analysis.summarize(argparse.Namespace(runs=str(root), out=str(Path(d)/'s')))
            md = next(Path(d, 's').glob('*.md')).read_text()
            self.assertIn('HC/P', md)
            self.assertTrue(res['matrix_complete'])
    def compare(self, d, ref_lp, cand_lp, atol, cand_ids=None):
        roots = []
        for name, policy, lp, ids in [('ref', 'NC', ref_lp, [1, 2, 3]), ('cand', 'B2', cand_lp, cand_ids or [1, 2, 3])]:
            row = {'type': 'request', 'status': 'ok', 'event_id': 0, 'prompt_sha256': 'p', 'text': 'abc',
                   'output_ids': ids, 'output_token_logprobs': lp}
            write_run(Path(d)/name, policy, [row]); roots.append(Path(d)/name)
        return analysis.compare(argparse.Namespace(reference=str(roots[0]), candidate=str(roots[1]), policy='B2',
                                                   reference_policy='NC', logprob_atol=atol,
                                                   out=str(Path(d)/'check.json')))
    def test_compare_logprob_tolerance(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.compare(d, [-1.0, -2.0, -3.0], [-1.0, -2.001, -3.0], 0.01)
            self.assertTrue(r['passed']); self.assertAlmostEqual(r['max_abs_logprob_diff'], 0.001)
            self.assertEqual(r['logprob_positions'], 3)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(RuntimeError):
                self.compare(d, [-1.0, -2.0, -3.0], [-1.0, -2.5, -3.0], 0.01)

class Transfers(unittest.TestCase):
    def test_deltas_and_unknowns(self):
        a = {'sglang:load_back_tokens_total': 10, 'sglang:load_back_bytes_total': 1e9,
             'sglang:load_back_duration_seconds_sum': 1.0, 'sglang:load_back_duration_seconds_count': 4}
        b = {'sglang:load_back_tokens_total': 30, 'sglang:load_back_bytes_total': 3e9,
             'sglang:load_back_duration_seconds_sum': 2.0, 'sglang:load_back_duration_seconds_count': 8}
        r = analysis.transfer_profile([{'metrics_at_start': a, 'metrics_at_end': b}]*2)
        self.assertEqual((r['transfer_load_back_tokens'], r['transfer_load_back_bytes']), (40, 4e9))
        self.assertEqual(r['transfer_load_back_mean_ms'], 250.0)
        self.assertEqual(r['transfer_load_back_gb_s'], 2.0)
        self.assertIsNone(r['transfer_backup_bytes'])  # never scraped: unknown, not zero
        self.assertIsNone(analysis.transfer_profile([])['transfer_load_back_tokens'])
        self.assertIsNone(analysis.transfer_profile([{'metrics_at_start': {'error': 'x'}, 'metrics_at_end': b}])
                          ['transfer_load_back_tokens'])

class E4Compare(unittest.TestCase):
    def test_request_order_ignores_event_ids_but_checks_prompts(self):
        with tempfile.TemporaryDirectory() as d:
            for name, ids, sha in [('ref', [0, 4], ['p0', 'p1']), ('cand', [0, 6], ['p0', 'p1']), ('bad', [0, 6], ['p0', 'pX'])]:
                rows = [{'type': 'request', 'status': 'ok', 'event_id': i, 'prompt_sha256': h, 'text': 't',
                         'output_ids': [1]} for i, h in zip(ids, sha)]
                write_run(Path(d)/name, 'B0', rows)
            ns = lambda cand, match: argparse.Namespace(reference=str(Path(d)/'ref'), candidate=str(Path(d)/cand),
                policy='B0', reference_policy='B0', match=match, logprob_atol=None, out=str(Path(d)/'c.json'))
            with self.assertRaises(ValueError): analysis.compare(ns('cand', 'event'))
            self.assertTrue(analysis.compare(ns('cand', 'request_order'))['passed'])
            with self.assertRaises(ValueError): analysis.compare(ns('bad', 'request_order'))
            # Extra reference budget (E1 has 1.0, E4 does not) is ignored, a missing task is not.
            write_run(Path(d)/'ref', 'B0', [{'type': 'request', 'status': 'ok', 'event_id': 0, 'prompt_sha256': 'p0',
                                             'text': 't', 'output_ids': [1]}], budget=400)
            self.assertTrue(analysis.compare(ns('cand', 'request_order'))['passed'])
            write_run(Path(d)/'cand', 'B0', [{'type': 'request', 'status': 'ok', 'event_id': 0, 'prompt_sha256': 'p0',
                                              'text': 't', 'output_ids': [1]}], budget=999)
            with self.assertRaises(ValueError): analysis.compare(ns('cand', 'request_order'))

class ReplayMetrics(unittest.TestCase):
    def test_trace_row_has_both_ends(self):
        import io
        calls = []
        class FakeClient:
            def generate(self, tokens, n, extra, logprobs=None):
                return {'ttft_ms': 1.0, 'prompt_tokens': len(tokens), 'completion_tokens': n, 'cached_tokens': 0}
            def request(self, *a): return {}
        trace = {'task_id': 't', 'events': [{'id': 0, 'op': 'open', 'branch': 'r', 'input_ids': [1]},
                 {'id': 1, 'op': 'request', 'branch': 'r', 'input_ids': [1], 'max_new_tokens': 1},
                 {'id': 2, 'op': 'abandon', 'branch': 'r'}]}
        seq = iter([{'sglang:load_back_tokens_total': 1.0}, {'sglang:load_back_tokens_total': 5.0}])
        with mock.patch.object(runner, 'scrape', lambda base: next(seq)):
            log = io.StringIO(); runner.replay(FakeClient(), trace, 'B2', 'run', {}, log, metrics_base='http://x')
        row = json.loads(log.getvalue().splitlines()[-1])
        self.assertEqual(row['metrics_at_start']['sglang:load_back_tokens_total'], 1.0)
        self.assertEqual(row['metrics_at_end']['sglang:load_back_tokens_total'], 5.0)
