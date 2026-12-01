from optimize import *
import optimize, torch, json
from acuity import acuity
from common import *
orig = optimize.transform
def tr(raw):
    p = orig(raw); p['beta'] = torch.sigmoid(raw[8] + 3.0) * 1.2; return p
optimize.transform = tr
FX = dict(ov_abs=0.0, k=1e3)
p = fit(1.5, steps=250, fixed=FX, verbose=False)
p = {k: float(v) for k, v in p.items() if k not in ('ov_abs', 'k', 'kY')}
print('params', {k: round(v, 4) for k, v in p.items()})
base = dict(A=3.4, B=1.08, Fr=-0.31, qc=0.9, q0=0.22, ov_rel=0.015)
for src in ('kodak', 'urban'):
    sets = make_sets(src=src)
    if src == 'kodak': sets = {k: (d[TEST], g[TEST]) for k, (d, g) in sets.items()}
    for name, P in (('base', base), ('directional', p)):
        r = evaluate(lambda x: acuity(x, P), sets); lp = [r[k]['lpips'] for k in sets]
        print(f"[{src}] {name:12s} meanLP {sum(lp)/len(lp):.4f} | " + ' '.join(f"{v:.4f}" for v in lp) + f" | flick {temporal_flicker(lambda x: acuity(x, P), src=src):.2f}", flush=True)
json.dump(p, open('dir_params.json', 'w'))
