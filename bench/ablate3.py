from optimize import *
import optimize
from acuity import acuity
import torch.nn.functional as F
FX = dict(kY=0.0, ov_abs=0.0, k=1e3)
# 1) tau gate (reuse raw[3] slot, formerly k, as tau)
orig = optimize.transform
def tr_tau(raw):
    p = orig(raw); p['tau'] = F.softplus(raw[3]) * 0.1; return p
optimize.transform = tr_tau
p = fit(2.0, steps=200, fixed=FX, verbose=False)
report('tau_gate', lambda x: acuity(x, p))
print('   ', {k: round(v, 4) for k, v in p.items() if k not in FX}, flush=True)
optimize.transform = orig
# 2) per-set oracle: base params scaled by S with overshoot sweep
base = dict(A=3.052, B=1.122, Fr=-0.273, qc=0.903, q0=0.216, ov_rel=0.015)
sets = split(make_sets(), TEST)
for k_, (d, g) in sets.items():
    best = None
    for S in (0.5, 0.75, 1.0, 1.5, 2.0, 3.0):
        for ov in (0.015, 0.1, 0.25, 0.5):
            q = dict(base); q.update(A=base['A']*S, B=base['B']*S, Fr=base['Fr']*S, ov_rel=ov)
            with torch.no_grad(): v = lpips_score(q8(acuity(d, q)), g)
            if best is None or v < best[0]: best = (v, S, ov)
    print(f"oracle {k_:14s} lp {best[0]:.4f} S={best[1]} ov={best[2]}", flush=True)
