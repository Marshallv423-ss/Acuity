import torch
from common import *
from shader_ref import acuity_shader
from jag import measure
TE = list(range(1, 24, 2))
D = {'kodak': {k: (d[TE], g[TE]) for k, (d, g) in make_sets(src='kodak').items()}, 'urban': make_sets(src='urban')}
target = {2: 'blur0.9', 4: 'up50_bicub'}
with torch.no_grad():
    for pid in (2, 4):
        for mid in (None, (0.0, 2.0), (0.0, 4.0), (2.0, 2.0), (2.0, 4.0), (4.0, 4.0), (0.0, 6.0)):
            fn = lambda x: acuity_shader(x, preset=pid, mid=mid)
            ew, eo = edge_probe(fn); j, jw = measure(fn)
            lp = ' '.join(f"{s} {lpips_score(q8(fn(D[s][target[pid]][0])), D[s][target[pid]][1]):.4f}" for s in D)
            print(f"preset {pid} mid {mid}: flick K {temporal_flicker(fn):5.2f} | jag {j:5.2f} | edge {ew:.2f}px os {eo:4.1f}% AAedge {jw:.2f}px | LPIPS {lp}", flush=True)
