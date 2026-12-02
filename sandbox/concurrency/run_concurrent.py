"""Sandbox entry point (not part of the agentcache package): python3 sandbox/concurrency/run_concurrent.py ..."""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from conc_runner import run_concurrent  # noqa: E402  (sandbox/concurrency/conc_runner.py)

p = argparse.ArgumentParser()
p.add_argument('--config', required=True); p.add_argument('--traces', required=True); p.add_argument('--out', required=True)
p.add_argument('--deadline', type=float, default=None)
r = run_concurrent(p.parse_args())
print(json.dumps(r, indent=2))
sys.exit(75 if r.get('status') == 'incomplete' else 0)
