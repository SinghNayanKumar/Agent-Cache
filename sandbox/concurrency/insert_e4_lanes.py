"""One-shot (30/11): put the E4 modes before the widelong modes on the A100 lanes; append the H200 E4 replica."""
from pathlib import Path
E4 = [f'conc_fE1e4_fe4{b}{s}' for s in (100, 101, 102) for b in ('q', 'b')]
H = [m.replace('fE1e4_', 'fE1e4h200_') for m in E4]
def rewrite(p, f):
    lines = Path(p).read_text().splitlines()
    head = [l for l in lines if l.startswith('#')]
    modes = ' '.join(l for l in lines if not l.startswith('#')).split()
    new = f(modes)
    tmp = Path(p + '.new'); tmp.write_text('\n'.join(head + [' '.join(new)]) + '\n'); tmp.rename(p)
    print(p, ' '.join(new))
def a100(modes):
    modes = [m for m in modes if m not in E4]
    i = next((k for k, m in enumerate(modes) if m.startswith('conc_fwl')), len(modes))
    return modes[:i] + E4 + modes[i:]
for x in ('a', 'b', '3', '4', '5', '6'):
    rewrite(f'lanes_conf_{x}.txt', a100)
rewrite('lanes_conf_h200.txt', lambda m: [x for x in m if x not in H] + H)
