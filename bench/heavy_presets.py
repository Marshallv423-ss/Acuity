import itertools, torch
from common import *
from shader_ref import acuity_shader
from methods import BASELINES
TR, TE = list(range(0, 24, 2)), list(range(1, 24, 2))
K = make_sets(src='kodak')
train = {k: (d[TR], g[TR]) for k, (d, g) in K.items()}
grid = list(itertools.product((1.0, 1.25, 1.5, 1.75, 2.0), (0.9, 1.0), (0.015, 0.05, 0.1), (0.0, 0.01), (0.0, 0.02, 0.04)))
ins, refs = temporal_sequence(n_frames=8, n_imgs=8)
ins = [i[[0, 2, 4, 6]] for i in ins]; refs = [r[[0, 2, 4, 6]] for r in refs]
def flick(fn):
    o = [(q8(fn(x)) * LUMA).sum(1) for x in ins]; r = [(y * LUMA).sum(1) for y in refs]
    return sum(((o[t+1]-o[t])-(r[t+1]-r[t]))[:, 8:-8, 8:-8].abs().mean().item() for t in range(len(o)-1)) / (len(o)-1) * 1000
with torch.no_grad():
    f0 = flick(lambda x: acuity_shader(x))
    art = {}
    for cfg in grid:
        st, sb, ov, oa, gr = cfg
        fn = lambda x: acuity_shader(x, st, sb, ov, grain=gr, ov_abs=oa)
        art[cfg] = (edge_probe(fn)[1], flick(fn) * 16.07 / f0)
    D = {'kodak': {k: (d[TE], g[TE]) for k, (d, g) in K.items()}, 'urban': make_sets(src='urban')}
    comp_best = {}
    for key in ('blur0.9', 'up50_bicub'):
        for src in D:
            d, g = D[src][key]
            comp_best[(key, src)] = min((lpips_score(q8(f(d, **{p: v}, **kw)), g), f"{n} {p}={v}") for n, (f, p, vals, kw) in BASELINES.items() for v in vals)
    for limit in (17.0, 18.0):
        for key in ('blur0.9', 'up50_bicub'):
            ok = [c for c in grid if art[c][0] <= 10.0 and art[c][1] <= limit]
            d, g = train[key]
            cfg = min((lpips_score(q8(acuity_shader(d, c[0], c[1], c[2], grain=c[4], ov_abs=c[3])), g), c) for c in ok)[1]
            st, sb, ov, oa, gr = cfg; fn = lambda x: acuity_shader(x, st, sb, ov, grain=gr, ov_abs=oa)
            line = f"limit {limit} {key:11s} {str(cfg):32s} os {art[cfg][0]:4.1f}% flickK {temporal_flicker(fn):5.2f} |"
            for src in D:
                d, g = D[src][key]; a = lpips_score(q8(fn(d)), g); cb = comp_best[(key, src)]
                line += f" {src} {a:.4f} vs {cb[0]:.4f} ({cb[1]}) {100*(cb[0]-a)/cb[0]:+.0f}% |"
            print(line, flush=True)
