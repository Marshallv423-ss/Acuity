from optimize import *
from acuity import acuity
import json
LAM = 2.0
variants = {
 'full':            (dict(), None),
 'no_kY_ovabs':     (dict(), dict(kY=0.0, ov_abs=0.0)),
 'no_far':          (dict(far=False), dict(kY=0.0, ov_abs=0.0, Fr=0.0)),
 'no_contrast':     (dict(), dict(kY=0.0, ov_abs=0.0, k=1e3)),
 'no_noisedet':     (dict(), dict(kY=0.0, ov_abs=0.0, qc=0.0)),
 'no_limiter':      (dict(limiter=False), dict(kY=0.0, ov_abs=0.0)),
 'soft_p1':         (dict(soft_p=1.0), dict(kY=0.0, ov_abs=0.0)),
 'soft_p4':         (dict(soft_p=4.0), dict(kY=0.0, ov_abs=0.0)),
}
res = {}
for name, (opts, fixed) in variants.items():
    p = fit(LAM, steps=200, opts=opts, fixed=fixed, verbose=False)
    m = report(name, lambda x: acuity(x, p, **opts))
    res[name] = dict(p=p, m=m)
    print('   ', {k: round(v, 3) for k, v in p.items()}, flush=True)
json.dump(res, open('ablate.json', 'w'), indent=1)
