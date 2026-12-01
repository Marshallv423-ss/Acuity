import torch
from common import *
from shader_ref import acuity_shader, PRESETS
TE = list(range(1, 24, 2))
D = {'kodak': {k: (d[TE], g[TE]) for k, (d, g) in make_sets(src='kodak').items()}, 'urban': make_sets(src='urban')}
target = {1: 'blur0.6', 2: 'blur0.9', 3: 'up67_bilin', 4: 'up50_bicub', 5: 'blur0.7_noise'}
with torch.no_grad():
    for pid in (0, 2, 4, 1, 3, 5):
        for cap in (False, True):
            fn = lambda x: acuity_shader(x, preset=pid, nyq_cap=cap)
            key = target.get(pid)
            lps = ' '.join(f"{src} {lpips_score(q8(fn(D[src][key][0])), D[src][key][1]):.4f}" for src in D) if key else ''
            mean = '' if key else 'meanLP ' + ' '.join(f"{src} {sum(lpips_score(q8(fn(d)), g) for d, g in D[src].values())/6:.4f}" for src in D)
            print(f"preset {pid} cap={int(cap)} flick K {temporal_flicker(fn):5.2f} U {temporal_flicker(fn, src='urban'):5.2f} noise {noise_gain(fn):.2f} | {lps}{mean}", flush=True)
