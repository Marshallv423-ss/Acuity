import itertools, json, torch
from common import *
from shader_ref import acuity_shader
TR, TE = list(range(0, 24, 2)), list(range(1, 24, 2))
K = make_sets(src='kodak')
train = {k: (d[TR], g[TR]) for k, (d, g) in K.items()}
grid = list(itertools.product((0.5, 0.75, 1.0, 1.25, 1.5, 2.0), (0.3, 0.6, 0.9), (0.015, 0.1, 0.25), (0.0, 0.02, 0.04), (0.0, 0.02, 0.05)))
out = {}
with torch.no_grad():
    for key in ('blur0.6', 'blur0.9', 'up67_bilin', 'up50_bicub', 'blur0.7_noise'):
        d, g = train[key]
        sc = sorted((lpips_score(q8(acuity_shader(d, st, sb, ov, grain=gr, ov_abs=oa)), g), (st, sb, ov, oa, gr)) for st, sb, ov, oa, gr in grid)
        out[key] = sc[0][1]
        print(f"train-best {key:14s} lp {sc[0][0]:.4f} cfg {sc[0][1]}", flush=True)
json.dump(out, open('preset_train.json', 'w'))
