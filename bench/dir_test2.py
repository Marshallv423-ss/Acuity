import torch
from common import *
from shader_ref import acuity_shader
TE = list(range(1, 24, 2))
D = {'kodak': {k: (d[TE], g[TE]) for k, (d, g) in make_sets(src='kodak').items()}, 'urban': make_sets(src='urban')}
target = {0: None, 2: 'blur0.9', 4: 'up50_bicub'}
with torch.no_grad():
    for pid in (2, 4, 0):
        for beta, p in ((0.0, 0), (1.0, 2), (1.0, 4), (1.0, 8), (1.5, 4), (2.0, 8)):
            fn = lambda x: acuity_shader(x, preset=pid, dir_beta=beta, dir_p=p)
            ew, eo = edge_probe(fn)
            key = target[pid]
            if key:
                lp = ' '.join(f"{s} {lpips_score(q8(fn(D[s][key][0])), D[s][key][1]):.4f}" for s in D)
            else:
                lp = 'mean ' + ' '.join(f"{s} {sum(lpips_score(q8(fn(d)), g) for d, g in D[s].values())/6:.4f}" for s in D)
            print(f"preset {pid} beta {beta} p {p}: flick K {temporal_flicker(fn):5.2f} U {temporal_flicker(fn, src='urban'):5.2f} | edge {ew:.2f}px os {eo:4.1f}% | LPIPS {lp}", flush=True)
