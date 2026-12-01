import json, numpy as np
from scipy.optimize import minimize
def load(split):
    d = json.load(open(f'research/claude_p6_sweep_{split}.json')); lg = np.log(d['grid']); rows = []
    for v, cs in d['loss'].items():
        c = np.array(cs).T
        for i in range(c.shape[0]): rows.append((v, d['R1'][v][i], d['R1'][v][i] - d['R2'][v][i], c[i]))
    V = np.array([r[0] for r in rows]); R = np.array([r[1] for r in rows]); D = np.array([r[2] for r in rows]); C = np.stack([r[3] for r in rows])
    return V, R, D, C, lg
KEYV = ("sharp/native", "blur/mild", "blur/taa", "upscale/lanczos75", "blur/moderate", "blur/severe", "upscale/bilinear50", "noise/grain", "alias/subpixel")
def total(m, C, lg):
    lm = np.clip(np.log(m), lg[0], lg[-1]); return np.array([np.interp(a, lg, c) for a, c in zip(lm, C)])
def mapping(p, R, D):
    k, d0 = p
    return np.minimum(np.clip(1 + 4 * (R - .45), .5, 2), np.maximum(1.0, 1 + k * (D - d0)))
tr = load('train'); va = load('val')
best = None
for x0 in ([20, .15], [40, .17], [10, .12], [60, .18]):
    r = minimize(lambda p: total(mapping(p, tr[1], tr[2]), tr[3], tr[4]).mean(), x0, method="Nelder-Mead")
    if best is None or r.fun < best.fun: best = r
print("cap params", best.x)
for name, (V, R, D, C, lg) in (("train", tr), ("val", va)):
    for lab, m in (("fixed", np.ones_like(R)), ("P5", np.clip(1 + 4 * (R - .45), .5, 2)), ("P5+Dcap", mapping(best.x, R, D))):
        L = total(m, C, lg)
        print(f"{name:5s} {lab:8s} {L.mean():.4f} " + " ".join(f"{k.split('/')[1][:6]}={L[V == k].mean():.3f}" for k in KEYV))
