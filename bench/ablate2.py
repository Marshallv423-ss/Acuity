from optimize import *
from acuity import acuity
import json, sys
LAM = 2.0
FX = dict(kY=0.0, ov_abs=0.0, k=1e3)
variants = {
 'base_p4':     dict(),
 'hardclip':    dict(soft_p=float('inf')),
 'rng_far':     dict(rng_far=True),
 'per_channel': dict(per_channel=True),
 'linear':      dict(linear=True),
}
for name, opts in variants.items():
    p = fit(LAM, steps=200, opts=opts, fixed=FX, verbose=False)
    report(name, lambda x: acuity(x, p, **opts))
    print('   ', {k: round(v, 3) for k, v in p.items() if k not in FX}, flush=True)
