import itertools, json, torch
from common import *
from shader_ref import acuity_shader
TR = list(range(0, 24, 2))
sets = {k: (d[TR], g[TR]) for k, (d, g) in make_sets(src='kodak').items()}
ins, refs = temporal_sequence(n_frames=8, n_imgs=8)
ins = [i[[0, 2, 4, 6]] for i in ins]; refs = [r[[0, 2, 4, 6]] for r in refs]   # train images only
def flick(fn):
    o = [(q8(fn(x)) * LUMA).sum(1) for x in ins]; r = [(y * LUMA).sum(1) for y in refs]
    return sum(((o[t+1]-o[t])-(r[t+1]-r[t]))[:, 8:-8, 8:-8].abs().mean().item() for t in range(len(o)-1)) / (len(o)-1) * 1000
res = []
grid = itertools.product((0.5, 0.75, 1.0, 1.25), (0.3, 0.6, 0.9), (0.015, 0.1, 0.25), (0.0, 0.01, 0.02, 0.04), (0.0, 0.01, 0.02))
with torch.no_grad():
    for st, sb, ov, oa, gr in grid:
        fn = lambda x: acuity_shader(x, st, sb, ov, grain=gr, ov_abs=oa)
        lp = [lpips_score(q8(fn(d)), g) for d, g in sets.values()]
        res.append(dict(cfg=(st, sb, ov, oa, gr), lp=lp, mean=sum(lp) / len(lp)))
    res.sort(key=lambda r: r['mean'])
    cur = dict(cfg=(1.0, 0.9, 0.015, 0.0, 0.0)); fn = lambda x: acuity_shader(x)
    cur['lp'] = [lpips_score(q8(fn(d)), g) for d, g in sets.values()]; cur['mean'] = sum(cur['lp']) / 6
    for r in [cur] + res[:25]:
        st, sb, ov, oa, gr = r['cfg']
        r['flick'] = flick(lambda x: acuity_shader(x, st, sb, ov, grain=gr, ov_abs=oa)); r['J'] = r['mean'] + 1.5 * r['flick'] / 1000
    top = sorted([cur] + res[:25], key=lambda r: r['J'])
for r in top[:12] + [cur]:
    print(f"{str(r['cfg']):32s} J {r['J']:.4f} meanLP {r['mean']:.4f} flick {r['flick']:.2f} | " + ' '.join(f'{v:.4f}' for v in r['lp']), '<- current default' if r is cur else '')
json.dump(top[:12], open('grid_default.json', 'w'))
