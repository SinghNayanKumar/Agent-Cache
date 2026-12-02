"""End-to-end CPU run of `agentcache run` + summarize + compare against a fake engine."""
import argparse, csv, json, os, shutil, socket, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from agentcache import traces, runner, analysis

FAKE = str(Path(__file__).parent/'fake_engine')

def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]

class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.d, True)
        env = mock.patch.dict(os.environ, {'PYTHONPATH': FAKE + os.pathsep + os.environ.get('PYTHONPATH', '')})
        env.start(); self.addCleanup(env.stop)
        traces.generate_tree(argparse.Namespace(tasks=2, prefix=40, payload=30, branching=2, depth=2, output_tokens=3,
                             seed=5, revisit=0.5, toy=True, tokenizer=None, revision=None, split='dev',
                             out=str(self.d/'toy.json')))
        w = traces.read(self.d/'toy.json')
        w['meta'].update(toy=False, tokenizer='tok', tokenizer_revision='rev')  # pretend real ids
        (self.d/'t.json').write_text(json.dumps(w))
        (self.d/'model').mkdir()
    def config(self, **kw):
        c = {'model_path': str(self.d/'model'), 'model_revision': 'rev', 'tokenizer_id': 'tok', 'sglang_commit': 'fake',
             'agentcache_patch_commit': 'EDIT_ME', 'dtype': 'bfloat16', 'context_length': 4096,
             'mem_fraction_static': 0.8, 'budget_fractions': [0.5], 'budget_basis': 'working_set',
             'policies': ['NC', 'B0', 'B2', 'B3'], 'repeats': 1, 'seed': 1, 'port': free_port(),
             'startup_timeout_s': 30, 'request_timeout_s': 30, 'warmup_requests': 1, 'memory_sample_s': 0.05, **kw}
        p = self.d/f'c{len(list(self.d.glob("c*.json")))}.json'; p.write_text(json.dumps(c)); return p
    def test_run_summarize_compare(self):
        out = self.d/'run'
        runner.run(argparse.Namespace(config=str(self.config()), traces=str(self.d/'t.json'), out=str(out)))
        cells = sorted(p.name for p in out.iterdir() if p.is_dir())
        self.assertEqual(len(cells), 4)
        for c in cells:
            self.assertEqual(json.loads((out/c/'status.json').read_text())['status'], 'ok')
            self.assertTrue((out/c/'memory.jsonl').read_text().strip())
        res = analysis.summarize(argparse.Namespace(runs=str(out), out=str(self.d/'sum')))
        self.assertTrue(res['matrix_complete'])
        with open(self.d/'sum'/'summary.csv') as f:
            rows = {r['policy']: r for r in csv.DictReader(f)}
        self.assertEqual(float(rows['NC']['R_over_P']), 1.0)
        self.assertGreater(float(rows['B2']['HC_over_P']), 0)        # cap/2 device model forces host hits
        self.assertEqual(float(rows['B0']['HC_over_P']), 0)
        self.assertGreater(float(rows['B2']['transfer_load_back_tokens']), 0)
        r = analysis.compare(argparse.Namespace(reference=str(out), candidate=str(out), policy='B2', reference_policy='NC',
                                                match='event', logprob_atol=None, out=str(self.d/'cmp.json')))
        self.assertTrue(r['passed'])
    def test_seeded_repeats(self):
        # Paper protocol: repeat r replays seed r's manifest; caps come from the first seed and
        # analysis pools the seeds of one configuration (paired speedups need every repeat).
        paths = [str(self.d/'t.json')]
        for seed in (6, 7):
            traces.generate_tree(argparse.Namespace(tasks=2, prefix=40, payload=30, branching=2, depth=2, output_tokens=3,
                                 seed=seed, revisit=0.5, toy=True, tokenizer=None, revision=None, split='dev',
                                 out=str(self.d/f'toy{seed}.json')))
            w = traces.read(self.d/f'toy{seed}.json')
            w['meta'].update(toy=False, tokenizer='tok', tokenizer_revision='rev')
            (self.d/f't{seed}.json').write_text(json.dumps(w)); paths.append(str(self.d/f't{seed}.json'))
        with self.assertRaises(ValueError):   # three manifests need three repeats
            runner.run(argparse.Namespace(config=str(self.config()), traces=','.join(paths), out=str(self.d/'x')))
        out = self.d/'seeded'
        cfg = self.config(policies=['B0', 'B1_branch'], repeats=3)
        runner.run(argparse.Namespace(config=str(cfg), traces=','.join(paths), out=str(out)))
        shas = {json.loads(l)['repeat']: json.loads(l)['manifest_sha256']
                for f in out.glob('*/events.jsonl') for l in f.read_text().splitlines() if l.strip()}
        self.assertEqual({r: shas[r] for r in shas}, {r: traces.digest(traces.read(p)) for r, p in enumerate(paths)})
        res = analysis.summarize(argparse.Namespace(runs=str(out), out=str(self.d/'ssum')))
        self.assertTrue(res['matrix_complete'])
        with open(self.d/'ssum'/'summary.csv') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 2)                                   # one row per policy/budget, seeds pooled
        with open(self.d/'ssum'/'paired_speedups.csv') as f:
            paired = list(csv.DictReader(f))
        self.assertEqual(int(paired[0]['paired_tasks']), 6)   # 2 tasks x 3 seeds
        # Resume with the same seed list is accepted; a different list is refused.
        runner.run(argparse.Namespace(config=str(cfg), traces=','.join(paths), out=str(out), resume=True))
        with self.assertRaises(ValueError):
            runner.run(argparse.Namespace(config=str(cfg), traces=','.join(paths[::-1]), out=str(out), resume=True))
    def test_e0_logprobs(self):
        out = self.d/'e0'
        runner.run(argparse.Namespace(config=str(self.config(policies=['NC', 'B2'], correctness_top_logprobs=1)),
                                      traces=str(self.d/'t.json'), out=str(out)))
        r = analysis.compare(argparse.Namespace(reference=str(out), candidate=str(out), policy='B2', reference_policy='NC',
                                                match='event', logprob_atol=1e-3, out=str(self.d/'cmp.json')))
        self.assertEqual(r['max_abs_logprob_diff'], 0.0); self.assertTrue(r['logprob_within_tolerance'])
    def test_flag_mismatch_fails_closed(self):
        # The engine reports a different IO backend than requested: the cell must error, not measure.
        out = self.d/'bad'; orig = runner.verify_server
        lying = lambda info, c, cell: orig({**info, 'hicache_io_backend': 'direct'}, c, cell)
        with mock.patch.object(runner, 'verify_server', lying), self.assertRaises(RuntimeError):
            runner.run(argparse.Namespace(config=str(self.config(policies=['B2'])), traces=str(self.d/'t.json'), out=str(out)))
        self.assertEqual(json.loads(next(out.glob('*/status.json')).read_text())['status'], 'error')
    def test_resume_between_tasks(self):
        # A cell longer than one Slurm job: it pauses between tasks and the next job resumes it,
        # keeping finished tasks (the cache is reset before every task, so this is exact).
        out, cfg = self.d/'mid', str(self.config(policies=['B0']))
        ns = lambda **kw: argparse.Namespace(config=cfg, traces=str(self.d/'t.json'), out=str(out), **kw)
        offset, real = [0.0], runner.replay
        class Clock:
            def __getattr__(self, k): return getattr(time, k)
            def time(self): return time.time() + offset[0]
        def one_task_then_late(*a, **kw):
            r = real(*a, **kw); offset[0] = 1e5; return r
        with mock.patch.object(runner, 'time', Clock()), mock.patch.object(runner, 'replay', one_task_then_late):
            r = runner.run(ns(resume=True, deadline=time.time() + 2000))
        self.assertEqual(r['status'], 'incomplete')
        cell = next(p for p in out.iterdir() if p.is_dir())
        self.assertEqual(json.loads((cell/'status.json').read_text())['status'], 'partial')
        self.assertEqual(len(runner.read_tasks_done(cell)), 1)
        with (cell/'events.jsonl').open('a') as f:
            f.write('{"torn": "row of the task the job was killed in"}\n')
        c2 = json.loads(Path(cfg).read_text()); c2['port'] = free_port(); Path(cfg).write_text(json.dumps(c2))
        self.assertEqual(runner.run(ns(resume=True, deadline=None))['status'], 'ok')
        st = json.loads((cell/'status.json').read_text())
        self.assertEqual(st['status'], 'ok'); self.assertEqual(len(st['segments']), 2)
        self.assertEqual(len(runner.read_tasks_done(cell)), 2)
        rows = [json.loads(l) for l in (cell/'events.jsonl').read_text().splitlines()]
        self.assertFalse([r for r in rows if 'torn' in r])
        ref = self.d/'ref'
        c3 = json.loads(Path(cfg).read_text()); c3['port'] = free_port(); Path(cfg).write_text(json.dumps(c3))
        runner.run(argparse.Namespace(config=cfg, traces=str(self.d/'t.json'), out=str(ref)))
        ref_rows = [json.loads(l) for l in next(p for p in ref.iterdir() if p.is_dir()).joinpath('events.jsonl').read_text().splitlines()]
        key = lambda r: (r.get('task_id'), r.get('event_id'), r.get('op'))
        self.assertEqual(sorted(map(key, rows), key=str), sorted(map(key, ref_rows), key=str))
    def test_resume_after_time_limit(self):
        # Delta interactive jobs last <= 1 h: a run stops at the deadline and the next job resumes it.
        out, cfg = self.d/'res', str(self.config())
        ns = lambda **kw: argparse.Namespace(config=cfg, traces=str(self.d/'t.json'), out=str(out), **kw)
        r = runner.run(ns(resume=True, deadline=time.time()))  # no time for any cell
        self.assertEqual(r['status'], 'incomplete')
        first = json.loads((out/'plan.json').read_text())['cells'][0]
        name = f"000_{first['policy']}_{first['budget']}_r{first['repeat']}"
        (out/name).mkdir(); (out/name/'status.json').write_text('{"status": "starting"}')  # killed mid-cell
        c2 = json.loads(Path(cfg).read_text()); c2['port'] = free_port()  # next job, new port
        Path(cfg).write_text(json.dumps(c2))
        self.assertEqual(runner.run(ns(resume=True, deadline=None))['status'], 'ok')
        self.assertTrue((out/'complete.json').exists())
        self.assertTrue((out/'_interrupted'/f'{name}.partial1').is_dir())
        res = analysis.summarize(argparse.Namespace(runs=str(out), out=str(self.d/'rsum')))
        self.assertTrue(res['matrix_complete'])
        self.assertEqual(runner.run(ns(resume=True, deadline=None)).get('resumed'), True)  # idempotent
        with self.assertRaises(ValueError):  # a different config must never be appended to this run
            runner.run(argparse.Namespace(config=str(self.config(seed=2)), traces=str(self.d/'t.json'),
                                          out=str(out), resume=True, deadline=None))
