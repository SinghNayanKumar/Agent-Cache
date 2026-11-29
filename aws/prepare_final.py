"""Inside container: write the final-protocol configs (E0-E4) from configs/final.json.

Reuses the model pin and image digest written by aws/prepare.py (run that first).
Never overwrites an existing config. CPU only.
"""
import json
from pathlib import Path

root = Path('/work') if Path('/work/agentcache').is_dir() else Path(__file__).resolve().parents[1]
prov = root/'provenance'
model = json.loads((prov/'model.json').read_text())
if 'snapshot_path' not in model:
    raise SystemExit('Run aws/prepare.py first (model snapshot not recorded)')
image = (prov/'image.txt').read_text().strip()
base = json.loads((root/'configs/final.json').read_text())
base.update(model_path=model['snapshot_path'], model_revision=model['revision'],
            tokenizer_id=model['repo_id'], sglang_commit=image, engine_image_digest=image,
            engine_provenance_kind='docker_repo_digest')
patch = (prov/'agentcache_patch.txt')
if patch.exists():  # written by engine/apply_patch.sh once A0/A1 exist and pass acceptance tests
    base['agentcache_patch_commit'] = patch.read_text().strip()
have_ac = 'EDIT_ME' not in base['agentcache_patch_commit']
ac = ['A0', 'A1'] if have_ac else []
if have_ac:
    # A0/A1 = SGLang plugin engine/agentcache_sglang (selected by --radix-cache-backend agentcache).
    # engine_pythonpath loads the plugin for every policy of a config, so the baselines in the
    # same run use the same engine build (inert for them: no lifecycle events, default backend).
    base['engine_pythonpath'] = str(root/'engine')
    base['agentcache_server_args'] = ['--radix-cache-backend', 'agentcache']
    # The plugin needs SGLang's Python TreeCore (the default is Rust); every policy of a paired run
    # uses it, so A0/A1 and the baselines differ only in policy, not in tree implementation.
    base['engine_env'] = {'SGLANG_UNIFIED_RADIX_TREE_CORE_BACKEND': 'python'}
configs = {
    # HiCache smoke test on the small pilot manifest: flags, server_info and metrics.
    'aws_final_pilot': dict(base, context_length=8192, policies=['B2', 'B3'], budget_fractions=[0.5], repeats=1),
    # Bmax calibration (engine capacity without a cap); also enables budget_basis='bmax'.
    'aws_final_calibrate': dict(base, policies=['B0']),
    # E0: numerical/output check at the tightest budget, where eviction and reload paths run.
    'aws_final_e0': dict(base, policies=['NC', 'B0', 'B1', 'B1_branch', 'B2', 'B3'] + ac,
                         budget_fractions=[0.25], repeats=1, correctness_top_logprobs=1),
    # E1: memory pressure, full Table 1 matrix.
    'aws_final_e1': dict(base, policies=base['policies'] + ac),
    # E1 negative control (linear, append-only): its working set is about one request, so
    # 0.5 is raised to the tightest feasible cap (budget_clamped in the plan) and 1.0 = no pressure.
    'aws_final_e1_linear': dict(base, policies=base['policies'] + ac, budget_fractions=[0.5, 1.0],
                                budget_floor='largest_request'),
    # E2: workload sensitivity, one budget and repeat per sweep point (cost: see README).
    'aws_final_e2': dict(base, policies=['B0', 'B1_branch', 'B2'] + ac, budget_fractions=[0.5], repeats=1,
                         budget_floor='largest_request'),  # branching_1 / linear_control: see e1_linear
    # E4: perturbed close events; only lifecycle-driven policies consume them.
    'aws_final_e4': dict(base, policies=['B1_branch'] + ac, budget_fractions=[0.25, 0.5], repeats=3),
}
if have_ac:
    # Paired A-runs (the configs above predate A0/A1 and already exist, so they are kept):
    # A0 against the device-only baselines B0/B1_branch, A1 against HiCache B2, same engine build.
    pair = ['B0', 'B1_branch', 'B2', 'A0', 'A1']
    configs['aws_final_e0_ac'] = dict(base, policies=['NC', 'B0', 'A0', 'A1'], budget_fractions=[0.25],
                                      repeats=1, correctness_top_logprobs=20)
    configs['aws_final_e1_ac'] = dict(base, policies=pair)
    configs['aws_final_e1_linear_ac'] = dict(base, policies=pair, budget_fractions=[0.5, 1.0],
                                             budget_floor='largest_request')
    configs['aws_final_e2_ac'] = dict(base, policies=['B0', 'B1_branch', 'A0', 'A1'], budget_fractions=[0.5],
                                      repeats=1, budget_floor='largest_request')
    # Real SWE-agent trajectories on SWE-bench Lite (append-only), paper §4.1: 5 for debugging/tuning
    # (traces/real_lite_dev.json), 15 for evaluation (traces/real_lite_eval.json). Pressure needs the
    # largest-request floor, as for the linear control.
    configs['aws_final_real_dev_ac'] = dict(base, policies=pair, budget_fractions=[0.5], repeats=1,
                                            budget_floor='largest_request')
    configs['aws_final_real_ac'] = dict(base, policies=pair, budget_fractions=[0.5, 1.0],
                                        budget_floor='largest_request')
    # Paper's literal budget: 25/50/100 % of B_max measured on the same GPU (calibrate_ac). Expected to
    # show no pressure (RQ4: AgentCache is useless when the data fits); working_set runs are E1 proper.
    configs['aws_final_e1_bmax_ac'] = dict(base, policies=pair, budget_basis='bmax',
                                           bmax_file=str(root/'provenance/bmax_ac.json'))
    # Paper-default E2 points the main sweep cannot afford (traces/e2_paper): the 4x4 tree (depth 4,
    # 340 explored nodes, ~4,200 requests per cell; working set ~744k tokens, so 0.5 would exceed the
    # GPU's KV capacity: 0.25) and the 8,192-token observation, which fits 16,384 only at depth 1.
    configs['aws_final_e2_paper_ac'] = dict(base, policies=['B0', 'B1_branch', 'A0', 'A1'],
                                            budget_fractions=[0.25], repeats=1, budget_floor='largest_request')
    # Priority-only ablation (paper §4.2): A0 that never frees, closed branches only evicted first.
    configs['aws_final_e3_prio'] = dict(base, policies=['A0'], budget_fractions=[0.25, 0.5], repeats=3,
                                        agentcache_server_args=base['agentcache_server_args'] +
                                        ['--agentcache-priority-only'])
    configs['aws_final_e4_ac'] = dict(base, policies=['B1_branch', 'A0', 'A1'], budget_fractions=[0.25, 0.5],
                                      repeats=3)
    # E3 attribution: A0 = no CPU tier, A1 = CPU tier; synchronous-transfer variant via patch flag.
    configs['aws_final_e3'] = dict(base, policies=['A0', 'A1'], budget_fractions=[0.25, 0.5], repeats=3)
    configs['aws_final_e3_sync'] = dict(base, policies=['A1'], budget_fractions=[0.25, 0.5], repeats=3,
                                        agentcache_server_args=base['agentcache_server_args'] +
                                        ['--agentcache-sync-transfers'])
    # e3 split by policy (same cells), so the two halves can run on two GPUs of the same model.
    configs['aws_final_e3_a0'] = dict(configs['aws_final_e3'], policies=['A0'])
    configs['aws_final_e3_a1'] = dict(configs['aws_final_e3'], policies=['A1'])
    # Table 1 complete at the paper's B_max budgets: session-aware B1 and B1 + HiCache B3 on the
    # paired engine build (e1_bmax_ac has B0/B1_branch/B2/A0/A1), one config per GPU lane.
    configs['aws_final_e1_bmax_b1_ac'] = dict(configs['aws_final_e1_bmax_ac'], policies=['B1'])
    configs['aws_final_e1_bmax_b3_ac'] = dict(configs['aws_final_e1_bmax_ac'], policies=['B3'])
for name, value in configs.items():
    p = root/'configs'/f'{name}.json'
    if p.exists():
        print('Exists, kept:', p.name); continue
    p.write_text(json.dumps(value, indent=2) + '\n'); print('Created', p.name)
if not have_ac:
    print('A0/A1 omitted: no pinned AgentCache patch (provenance/agentcache_patch.txt). E3 not created.')
