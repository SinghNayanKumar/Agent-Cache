# Sandbox: concurrency + trace-variant hypothesis (not part of the reported results)

Hypothesis (Nayan + Samuel, 28/11): with one agent the working set fits and abandoning gives no gain;
with N agents sharing one GPU KV pool, freeing abandoned branches should cut recomputation.
Nothing here touches the paper, `agentcache/`, `configs/`, `traces/` or `runs/` of the main study.

- `sim/` CPU simulator (R/P only, no timing): `concurrency_sim.py`, `variants_sim.py`, outputs `out_*.txt`.
- `conc_runner.py` + `run_concurrent.py`: concurrent replay on the real engine (reuses agentcache.runner helpers read-only).
- `configs/`, `traces/` (built on Delta by `make_traces_conc.sh`), `runs/`, `logs/`: sandbox only.
- Delta: `bash sandbox/concurrency/multichainconc.sh sandbox/concurrency/lanes_conc.txt` (from the repo root).
- Test: `python3 -m unittest sandbox/concurrency/tests/test_concurrent.py`
