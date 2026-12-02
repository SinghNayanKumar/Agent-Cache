"""CPU run of sandbox/concurrency/conc_runner.py against the fake engine: N agents, one server per cell."""
import argparse, json, os, shutil, socket, tempfile, unittest
from pathlib import Path
from unittest import mock
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # sandbox/concurrency
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # repo root
from agentcache import traces  # noqa: E402
import conc_runner as concurrent  # noqa: E402

FAKE = str(Path(__file__).resolve().parents[3]/'tests'/'fake_engine')

def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]

class Concurrent(unittest.TestCase):
    def test_cells_and_summary(self):
        d = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, d, True)
        env = mock.patch.dict(os.environ, {'PYTHONPATH': FAKE + os.pathsep + os.environ.get('PYTHONPATH', '')})
        env.start(); self.addCleanup(env.stop)
        traces.generate_tree(argparse.Namespace(tasks=6, prefix=40, payload=30, branching=2, depth=2, output_tokens=3,
                             seed=5, revisit=0.5, toy=True, tokenizer=None, revision=None, split='dev',
                             out=str(d/'t.json')))
        (d/'model').mkdir()
        c = {'model_path': str(d/'model'), 'model_revision': 'rev', 'tokenizer_id': 'tok', 'sglang_commit': 'fake',
             'agentcache_patch_commit': 'EDIT_ME', 'dtype': 'bfloat16', 'context_length': 4096,
             'mem_fraction_static': 0.8, 'budgets': [100000], 'policies': ['B0', 'B1_branch'], 'repeats': 1,
             'seed': 1, 'port': free_port(), 'startup_timeout_s': 30, 'request_timeout_s': 30,
             'warmup_requests': 1, 'memory_sample_s': 0.05, 'concurrency': [1, 3], 'allow_toy': True}
        (d/'c.json').write_text(json.dumps(c))
        out = d/'run'
        r = concurrent.run_concurrent(argparse.Namespace(config=str(d/'c.json'), traces=str(d/'t.json'), out=str(out)))
        self.assertEqual(r['status'], 'ok'); self.assertEqual(len(r['cells']), 4)
        n_req = sum(1 for t in traces.read(d/'t.json')['traces'] for e in t['events'] if e['op'] == 'request')
        for cell in (p for p in out.iterdir() if p.is_dir()):
            st = json.loads((cell/'status.json').read_text())
            self.assertEqual(st['status'], 'ok')
            self.assertEqual(st['summary']['requests'], n_req)
            argv = json.loads((cell/'command.json').read_text())
            self.assertEqual(argv[argv.index('--max-running-requests')+1], str(st['concurrency']))
            if st['concurrency'] == 3:
                self.assertEqual(len(list(cell.glob('events_a*.jsonl'))), 3)
        # resume of a complete run is a no-op
        r2 = concurrent.run_concurrent(argparse.Namespace(config=str(d/'c.json'), traces=str(d/'t.json'), out=str(out)))
        self.assertEqual(len(r2['cells']), 4)

if __name__ == '__main__':
    unittest.main()
