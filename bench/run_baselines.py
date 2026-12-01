import json, sys, torch
from common import *
from methods import BASELINES
sets = make_sets()
keys = list(sets.keys())
res = {}
def row(name, fn):
    r = evaluate(fn, sets)
    r['_noise'] = noise_gain(fn); r['_flicker'] = temporal_flicker(fn)
    res[name] = r
    print(f"{name:28s}", ' '.join(f"{r[k]['lpips']:.4f}" for k in keys), f"| halo(b0.9) {r['blur0.9']['halo']:.2f} noise {r['_noise']:.2f} flick {r['_flicker']:.2f}", flush=True)
print(' '*28, ' '.join(f"{k[:6]:>6s}" for k in keys))
row('identity', lambda x: x)
for name, (fn, p, vals, kw) in BASELINES.items():
    for v in vals:
        row(f"{name} {p}={v}", lambda x, fn=fn, p=p, v=v, kw=kw: fn(x, **{p: v}, **kw))
json.dump(res, open('results_baselines.json', 'w'), indent=1)
