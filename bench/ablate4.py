from optimize import *
import optimize, torch
from acuity import acuity
import torch.nn.functional as F
FX = dict(kY=0.0, ov_abs=0.0, k=1e3)
orig = optimize.transform
def mk(al=False, qA=False):
    def tr(raw):
        p = orig(raw)
        if al: p['al'] = torch.sigmoid(raw[3] * 0 + raw[8])  # reuse kY slot for alpha
        if qA: p['qA_only'] = True
        return p
    return tr
for lam in (1.0, 2.0):
    for name, (al, qA) in {'base': (False, False), 'qA_only': (False, True), 'aniso': (True, False), 'aniso+qA': (True, True)}.items():
        optimize.transform = mk(al, qA)
        fx = dict(ov_abs=0.0, k=1e3) if al else FX
        p = fit(lam, steps=200, fixed=fx, verbose=False)
        if qA: p['qA_only'] = True
        report(f"{name} lam={lam}", lambda x: acuity(x, p))
        print('   ', {k: round(float(v), 3) for k, v in p.items() if k not in ('ov_abs', 'k')}, flush=True)
