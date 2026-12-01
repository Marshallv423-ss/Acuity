from optimize import *
import optimize, torch, json
from acuity import acuity
FX = dict(kY=0.0, ov_abs=0.0, k=1e3)
out = {}
for lam in (1.0, 1.5):
    for far in (True, False):
        for sp in (2.0, 4.0):
            opts = dict(far=far, soft_p=sp)
            fx = dict(FX, **({} if far else {'Fr': 0.0}))
            p = fit(lam, steps=250, opts=opts, fixed=fx, verbose=False)
            p = {k: v for k, v in p.items() if k not in FX}
            m = report(f"lam={lam} far={int(far)} p={int(sp)}", lambda x: acuity(x, p, **opts))
            print('   ', {k: round(v, 4) for k, v in p.items()}, flush=True)
            out[f"{lam}_{int(far)}_{int(sp)}"] = dict(p=p, m=m)
json.dump(out, open('final_fit.json', 'w'), indent=1)
