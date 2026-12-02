import argparse
import json
import sys
from pathlib import Path
from . import traces, runner, analysis

def main():
    p=argparse.ArgumentParser(description='AgentCache pipeline; GPU-only serial replay')
    s=p.add_subparsers(dest='command',required=True)
    g=s.add_parser('make-traces',help='Midterm generator (unchanged; reproduces midterm manifests)')
    for key,default in [('tasks',10),('prefix',2048),('payload',2048),('branches',4),('output-tokens',128),('seed',42)]:
        g.add_argument('--'+key,type=int,default=default)
    g.add_argument('--linear',action='store_true');g.add_argument('--toy',action='store_true')
    g.add_argument('--tokenizer');g.add_argument('--revision')
    g.add_argument('--split',choices=['dev','heldout'],default='dev')
    g.add_argument('--out',required=True)
    t=s.add_parser('make-tree',help='Parameterized search-tree workload (E2)')
    for key,default in [('tasks',10),('prefix',2048),('payload',2048),('branching',4),('depth',1),
                        ('output-tokens',128),('seed',42)]:
        t.add_argument('--'+key,type=int,default=default)
    t.add_argument('--revisit',type=float,default=1.0)
    t.add_argument('--toy',action='store_true');t.add_argument('--tokenizer');t.add_argument('--revision')
    t.add_argument('--split',choices=['dev','heldout'],default='dev');t.add_argument('--out',required=True)
    w=s.add_parser('make-sweep',help='One-factor-at-a-time E2 manifests from a sweep spec')
    w.add_argument('--spec',required=True);w.add_argument('--out-dir',required=True)
    w.add_argument('--toy',action='store_true');w.add_argument('--tokenizer');w.add_argument('--revision')
    e=s.add_parser('perturb',help='E4: withhold/delay close events')
    e.add_argument('--traces',required=True);e.add_argument('--out',required=True)
    e.add_argument('--drop',type=float,default=0.5);e.add_argument('--delay',type=float,default=0.0)
    e.add_argument('--lag',type=int,default=8);e.add_argument('--seed',type=int,default=7)
    m=s.add_parser('convert-messages',help='Recorded chat trajectories -> append-only manifest')
    m.add_argument('--input',required=True);m.add_argument('--out',required=True)
    m.add_argument('--source',required=True);m.add_argument('--agent-commit',default=None)
    m.add_argument('--toy',action='store_true');m.add_argument('--tokenizer');m.add_argument('--revision')
    m.add_argument('--max-new-tokens',type=int,default=512);m.add_argument('--context-length',type=int,default=16384)
    m.add_argument('--split',choices=['dev','heldout'],default='heldout')
    v=s.add_parser('validate');v.add_argument('--traces',required=True)
    for name in ('plan','run'):
        q=s.add_parser(name);q.add_argument('--config',required=True);q.add_argument('--traces',required=True)
        if name=='run':
            q.add_argument('--out',required=True)
            q.add_argument('--resume',action='store_true',
                           help='Continue an existing run dir with the same config/traces; skip finished cells')
            q.add_argument('--deadline',type=float,default=None,
                           help='Unix time; stop before a cell that would not finish in time (exit 75)')
    k=s.add_parser('calibrate',help='Measure Bmax: KV slots the engine allocates with no explicit cap')
    k.add_argument('--config',required=True);k.add_argument('--out',required=True)
    a=s.add_parser('summarize');a.add_argument('--runs',required=True);a.add_argument('--out',required=True)
    c=s.add_parser('compare');c.add_argument('--reference',required=True);c.add_argument('--candidate',required=True)
    c.add_argument('--reference-policy',default='NC',choices=sorted(runner.POLICIES))
    c.add_argument('--policy',choices=sorted(runner.POLICIES),required=True);c.add_argument('--out',required=True)
    c.add_argument('--match',choices=['event','request_order'],default='event',
                   help='request_order: E4, compare a perturbed manifest with its source')
    c.add_argument('--logprob-atol',type=float,default=None,
                   help='Tolerance for max |logprob| difference; calibrate it with NC-vs-NC repeats first')
    args=p.parse_args()
    if args.command=='make-traces': result=traces.generate(args)
    elif args.command=='make-tree': result=traces.generate_tree(args)
    elif args.command=='make-sweep': result=traces.generate_sweep(args)
    elif args.command=='perturb': result=traces.perturb(args)
    elif args.command=='convert-messages': result=traces.convert_messages(args)
    elif args.command=='validate': result=traces.validate(traces.read(args.traces))
    elif args.command=='plan': result=runner.plan(runner.load_config(args.config),traces.read(args.traces))
    elif args.command=='run': result=runner.run(args)
    elif args.command=='calibrate': result=runner.calibrate(args)
    elif args.command=='summarize': result=analysis.summarize(args)
    else: result=analysis.compare(args)
    print(json.dumps(result,indent=2))
    if isinstance(result,dict) and result.get('status')=='incomplete':
        sys.exit(75)  # EX_TEMPFAIL: resubmit with --resume

if __name__=='__main__':main()
