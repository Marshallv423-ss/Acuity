"""NG-E1 (diagnostic + candidate): least-squares correction kernels (residual ref - in from orbit differences), global
D4 and hashed by structure (8 orientations x 3 coherence x 3 gradient strength, centrosymmetric 5x5) on TRAIN =
CGVQD dev + FH6 dev + splat dev (real renders; BSDS excluded). Reports per bucket whether the MSE-optimal kernel
sharpens (mid-band response along the normal / tangent) and the in-sample MSE gain. -> research/claude_ng_lsfit.json"""
import json, math
import numpy as np, torch
import ng_proto as ng
from _p9_pareto import data

TRAIN = ("dev", "fh6_dev", "splat_dev")


def resp(K, fx, fy):
    r = K.shape[0] // 2
    return float(sum(K[j, i] * math.cos(2 * math.pi * (fx * (i - r) + fy * (j - r))) for j in range(K.shape[0]) for i in range(K.shape[1])))


@torch.inference_mode()
def main():
    h = ng.raisr_hash()
    glob_d4 = ng.LSFit(3, 1, "d4"); hashed = ng.LSFit(2, h.buckets, "point")
    for sp in TRAIN:
        for grp, x, r in data(sp):
            for k in range(x.shape[0]):
                glob_d4.add(x[k:k + 1], r[k:k + 1]); hashed.add(x[k:k + 1], r[k:k + 1], h)
            print(sp, grp, flush=True)
    wg = glob_d4.solve(); wh = hashed.solve(1e-3)
    out = {"global_d4_r3": wg[0].tolist(), "hashed_r2": wh.tolist(), "counts": [float(hashed.A[b].trace()) for b in range(h.buckets)]}
    Kg = ng.kernel_from(wg[0], glob_d4.orbits, 3)  # fitted correction = Kg * y (DC-free); positive response = sharpening
    print("global D4 7x7 correction response:", " ".join(f"{f:.2f}:{resp(Kg, f, 0):+.3f}" for f in (0.1, 0.2, 0.25, 0.3, 0.4, 0.5)))
    rows = []
    for b in range(h.buckets):
        a, rem = divmod(b, 9); c, s = divmod(rem, 3)
        th = (a + 0.5) * math.pi / 8
        K = ng.kernel_from(wh[b], hashed.orbits, 2)
        nrm = resp(K, 0.25 * math.cos(th), 0.25 * math.sin(th)); tan = resp(K, -0.25 * math.sin(th), 0.25 * math.cos(th))
        rows.append({"bucket": b, "angle": a, "coh": c, "strength": s, "normal_0.25": nrm, "tangent_0.25": tan})
    out["buckets"] = rows
    json.dump(out, open("research/claude_ng_lsfit.json", "w"), indent=0)
    for c in range(3):
        for s in range(3):
            sel = [r for r in rows if r["coh"] == c and r["strength"] == s]
            print(f"coh{c} str{s}: normal {np.mean([r['normal_0.25'] for r in sel]):+.3f} tangent {np.mean([r['tangent_0.25'] for r in sel]):+.3f}")


main()
