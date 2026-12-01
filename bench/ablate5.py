from optimize import *
import optimize, torch
from acuity import acuity
import torch.nn.functional as F
orig = optimize.transform
def tr(raw):
    p = orig(raw)
    p['gt'] = F.softplus(raw[3]) * 0.05      # gate threshold (reuses k slot)
    p['gfl'] = torch.sigmoid(raw[8] + 3.0)   # floor gain below threshold (reuses kY slot)
    return p
optimize.transform = tr
for lam in (1.0, 2.0):
    p = fit(lam, steps=250, fixed=dict(ov_abs=0.0), verbose=False)
    p.pop('k', None); p.pop('kY', None)
    report(f"sobel_gate lam={lam}", lambda x: acuity(x, p))
    print('   ', {k: round(float(v), 4) for k, v in p.items()}, flush=True)
