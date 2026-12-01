"""Phase 5: per-image strength oracle on BSDS train and a fitted m(R, D) mapping, D = R1 - R2 (scale-relative cue).
Step 1 (sweep): constant m in GRID with the P5 noise floor -> per-image Codex-style loss -> research/claude_p6_sweep_<split>.json.
Step 2 (fit): minimise the summed interpolated loss over mapping parameters.
Usage: python fit_p6.py sweep [split] [count] | python fit_p6.py fit [split]"""
import sys, json, math
import numpy as np
import torch
from exp_p4 import model
from exp_spatial import setup
from benchmark_spatial import evaluate
from sev_cues2 import ratio
from candidate_ref import slope_cue

GRID = (0.25, 0.4, 0.6, 0.8, 1.0, 1.25, 1.6, 2.0, 2.6, 3.4, 4.5)
P5 = {"rsmooth": 1, "rmed": True, "valid": 1e-4, "noise": [1, "min"]}
W = (("lpips", 0.53, 0.035), ("gradient_rmse", 0.22, 9.0), ("luma_rmse", 0.18, 8.0), ("chroma_rmse", 0.07, 8.0))


def loss(res, ref, v):
    return sum(w * np.asarray(res[v][k]) / (np.asarray(ref[v][k]).mean() + f) for k, w, f in W)


def feats(x):
    q = slope_cue(x[:, :3], 1)
    o1, t1 = ratio(q, 1)
    o2, t2 = ratio(q, 2)
    s = lambda a: a.sum((1, 2, 3))
    return (2 * s(o1) / s(t1).clamp_min(1e-6)).tolist(), (2 * s(o2) / s(t2).clamp_min(1e-6)).tolist()


def sweep(split, count):
    truth, inputs, metrics, ref = setup(split, count)
    out = {"grid": GRID, "loss": {}, "R1": {}, "R2": {}}
    with torch.no_grad():
        for fam, name, x in inputs:
            out["R1"][f"{fam}/{name}"], out["R2"][f"{fam}/{name}"] = feats(x.cuda())
        for mv in GRID:
            res = evaluate(model({**P5, "lo": mv, "hi": mv}), truth, inputs, metrics)
            for v in res:
                out["loss"].setdefault(v, []).append(loss(res, ref, v).tolist())
            print("m", mv, flush=True)
    json.dump(out, open(f"research/claude_p6_sweep_{split}.json", "w"))


def fit(split):
    d = json.load(open(f"research/claude_p6_sweep_{split}.json"))
    lg = np.log(d["grid"])
    rows = []  # (variant, R1, D, loss curve)
    for v, curves in d["loss"].items():
        c = np.asarray(curves).T  # images x grid
        for i in range(c.shape[0]):
            r1, r2 = d["R1"][v][i], d["R2"][v][i]
            rows.append((v, r1, r1 - r2, c[i]))
    R = np.array([r[1] for r in rows]); D = np.array([r[2] for r in rows]); C = np.stack([r[3] for r in rows])
    best = np.exp(lg[C.argmin(1)])

    def total(m):
        lm = np.clip(np.log(m), lg[0], lg[-1])
        return np.array([np.interp(a, lg, c) for a, c in zip(lm, C)])

    variants = sorted({r[0] for r in rows}, key=lambda v: list(d["loss"]).index(v))
    vid = np.array([variants.index(r[0]) for r in rows])

    def report(name, m):
        L = total(m)
        print(f"{name:28s} total {L.mean():.4f}  " + " ".join(
            f"{v.split('/')[1][:7]}={L[vid == j].mean():.3f}" for j, v in enumerate(variants) if v in KEYV), flush=True)
        return L.mean()

    global KEYV
    KEYV = ("sharp/native", "blur/mild", "blur/taa", "upscale/lanczos75", "blur/moderate", "blur/severe", "upscale/bilinear50", "noise/grain", "alias/subpixel")
    report("oracle per image", best)
    report("fixed m=1", np.ones_like(R))
    report("P5 map (image R)", np.clip(1 + 4 * (R - 0.45), 0.5, 2))
    # fitted: log m = a + b (R - 0.45) + c (D - 0.15), clamp [lo, hi]
    from scipy.optimize import minimize
    res = {}
    for lo, hi in ((0.5, 2.0), (0.4, 3.0), (0.3, 4.5)):
        for form in ("R", "D", "RD"):
            def f(p):
                a, b, c = p
                b = b if "R" in form else 0.0
                c = c if "D" in form else 0.0
                return np.clip(np.exp(a + b * (R - 0.45) + c * (D - 0.15)), lo, hi)
            best_p = None
            for x0 in ([0, 4, 0], [0, 2, 10], [0, 6, 20], [0, 0, 10]):
                r = minimize(lambda p: total(f(p)).mean(), x0, method="Nelder-Mead", options={"xatol": 1e-3, "fatol": 1e-6, "maxiter": 2000})
                if best_p is None or r.fun < best_p.fun:
                    best_p = r
            name = f"fit {form} [{lo},{hi}] " + ",".join(f"{v:.2f}" for v in best_p.x)
            res[name] = {"params": best_p.x.tolist(), "lo": lo, "hi": hi, "form": form, "total": report(name, f(best_p.x))}
    json.dump(res, open(f"research/claude_p6_fit_{split}.json", "w"), indent=1)


if __name__ == "__main__":
    if sys.argv[1] == "sweep":
        sweep(sys.argv[2] if len(sys.argv) > 2 else "train", int(sys.argv[3]) if len(sys.argv) > 3 else 32)
    else:
        fit(sys.argv[2] if len(sys.argv) > 2 else "train")
