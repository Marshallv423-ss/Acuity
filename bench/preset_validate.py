import json, torch
from common import *
from shader_ref import acuity_shader
from methods import BASELINES
TE = list(range(1, 24, 2))
P = json.load(open('preset_train.json'))
D = {'kodak': {k: (d[TE], g[TE]) for k, (d, g) in make_sets(src='kodak').items()}, 'urban': make_sets(src='urban')}
with torch.no_grad():
    for src, sets in D.items():
        for key, cfg in P.items():
            d, g = sets[key]; st, sb, ov, oa, gr = cfg
            a = lpips_score(q8(acuity_shader(d, st, sb, ov, grain=gr, ov_abs=oa)), g)
            a0 = lpips_score(q8(acuity_shader(d)), g)
            comp = min((lpips_score(q8(fn(d, **{p: v}, **kw)), g), f"{n} {p}={v}") for n, (fn, p, vals, kw) in BASELINES.items() for v in vals)
            print(f"[{src}] {key:14s} Acuity preset {a:.4f} (default {a0:.4f}) | best competitor (test-tuned) {comp[0]:.4f} {comp[1]:24s} -> {'WIN' if a < comp[0] else 'LOSS'} {100*(comp[0]-a)/comp[0]:+.0f}%", flush=True)
