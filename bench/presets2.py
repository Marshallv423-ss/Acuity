import itertools, json, torch
from common import *
from shader_ref import acuity_shader
from methods import BASELINES
TR, TE = list(range(0, 24, 2)), list(range(1, 24, 2))
K = make_sets(src='kodak')
train = {k: (d[TR], g[TR]) for k, (d, g) in K.items()}
grid = list(itertools.product((0.5, 0.75, 1.0, 1.25, 1.5, 2.0), (0.3, 0.6, 0.9), (0.015, 0.05, 0.1, 0.25), (0.0, 0.01, 0.02, 0.04), (0.0, 0.02, 0.05)))
ins, refs = temporal_sequence(n_frames=8, n_imgs=8)
ins = [i[[0, 2, 4, 6]] for i in ins]; refs = [r[[0, 2, 4, 6]] for r in refs]
def flick(fn):
    o = [(q8(fn(x)) * LUMA).sum(1) for x in ins]; r = [(y * LUMA).sum(1) for y in refs]
    return sum(((o[t+1]-o[t])-(r[t+1]-r[t]))[:, 8:-8, 8:-8].abs().mean().item() for t in range(len(o)-1)) / (len(o)-1) * 1000
ok = []
with torch.no_grad():
    f0 = flick(lambda x: acuity_shader(x))
    for cfg in grid:
        st, sb, ov, oa, gr = cfg
        fn = lambda x: acuity_shader(x, st, sb, ov, grain=gr, ov_abs=oa)
        w, o = edge_probe(fn)
        if o <= 10.0 and flick(fn) <= 20.0 * f0 / 16.07:   # train-sequence flicker scaled to the full-sequence limit of 20
            ok.append(cfg)
    print(len(ok), 'of', len(grid), 'configs pass artifact limits', flush=True)
    sel = {}
    for key in ('blur0.6', 'blur0.9', 'up67_bilin', 'up50_bicub', 'blur0.7_noise'):
        d, g = train[key]
        sel[key] = min((lpips_score(q8(acuity_shader(d, st, sb, ov, grain=gr, ov_abs=oa)), g), (st, sb, ov, oa, gr)) for st, sb, ov, oa, gr in ok)[1]
    json.dump(sel, open('preset_train2.json', 'w'))
    D = {'kodak': {k: (d[TE], g[TE]) for k, (d, g) in K.items()}, 'urban': make_sets(src='urban')}
    for key, cfg in sel.items():
        st, sb, ov, oa, gr = cfg; fn = lambda x: acuity_shader(x, st, sb, ov, grain=gr, ov_abs=oa)
        w, o = edge_probe(fn)
        line = f"{key:14s} {str(cfg):30s} os {o:4.1f}% flick {temporal_flicker(fn):5.2f} noise {noise_gain(fn):.2f} |"
        for src, sets in D.items():
            d, g = sets[key]
            a = lpips_score(q8(fn(d)), g)
            comp = min((lpips_score(q8(f(d, **{p: v}, **kw)), g), f"{n}={v}") for n, (f, p, vals, kw) in BASELINES.items() for v in vals)
            line += f" {src} {a:.4f} vs {comp[0]:.4f} ({comp[1]}) {100*(comp[0]-a)/comp[0]:+.0f}% |"
        print(line, flush=True)
