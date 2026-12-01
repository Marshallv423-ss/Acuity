import json, sys, numpy as np
from scipy.optimize import minimize
split = sys.argv[1] if len(sys.argv) > 1 else 'train'
d = json.load(open(f'research/claude_p6_sweep_{split}.json')); lg = np.log(d['grid'])
rows = []
for v, cs in d['loss'].items():
    c = np.array(cs).T
    for i in range(c.shape[0]):
        rows.append((v, d['R1'][v][i], d['R1'][v][i] - d['R2'][v][i], c[i]))
V = [r[0] for r in rows]; R = np.array([r[1] for r in rows]) - .45; D = np.array([r[2] for r in rows]) - .15; C = np.stack([r[3] for r in rows])
def total(m):
    lm = np.clip(np.log(m), lg[0], lg[-1]); return np.array([np.interp(a, lg, c) for a, c in zip(lm, C)])
KEYV = ("sharp/native", "blur/mild", "blur/taa", "upscale/lanczos75", "blur/moderate", "blur/severe", "upscale/bilinear50", "noise/grain", "alias/subpixel")
def rep(n, m):
    L = total(m); print(f"{n:34s} {L.mean():.4f} " + " ".join(f"{k.split('/')[1][:6]}={L[[v == k for v in V]].mean():.3f}" for k in KEYV)); return L.mean()
FORMS = {
 "lin": lambda p: p[0] + p[1]*R + p[2]*D,
 "quad": lambda p: p[0] + p[1]*R + p[2]*D + p[3]*D*D + p[4]*R*D + p[5]*R*R,
 "R-kD": lambda p: p[0] + p[1]*D + p[2]*(R - p[3]*D),   # severity via D, content via R residual
}
NP = {"lin": 3, "quad": 6, "R-kD": 4}
out = {}
if split == 'train':
    rep("fixed", np.ones_like(R)); rep("P5 map", np.clip(1 + 4 * R, .5, 2))
    for lo, hi in ((0.25, 4.5), (0.5, 3.0)):
        for f, fn in FORMS.items():
            best = None
            for s in range(12):
                x0 = np.random.default_rng(s).normal(0, [0.3] + [5] * (NP[f] - 1)) if s else np.zeros(NP[f])
                r = minimize(lambda p: total(np.clip(np.exp(fn(p)), lo, hi)).mean(), x0, method="Nelder-Mead", options={"maxiter": 6000, "xatol": 1e-4, "fatol": 1e-7})
                if best is None or r.fun < best.fun: best = r
            n = f"{f} [{lo},{hi}]"
            out[n] = {"form": f, "lo": lo, "hi": hi, "p": best.x.tolist(), "train": rep(n + " " + ",".join(f"{x:.1f}" for x in best.x), np.clip(np.exp(fn(best.x)), lo, hi))}
    json.dump(out, open('research/claude_p6_fit2.json', 'w'), indent=1)
else:
    out = json.load(open('research/claude_p6_fit2.json'))
    rep("fixed", np.ones_like(R)); rep("P5 map", np.clip(1 + 4 * R, .5, 2)); rep("oracle", np.exp(lg[C.argmin(1)]))
    for n, o in out.items():
        rep(n, np.clip(np.exp(FORMS[o["form"]](np.array(o["p"]))), o["lo"], o["hi"]))
