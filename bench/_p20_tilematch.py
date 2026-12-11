"""P20 H3 screening (research/P20_RESEARCH.md): could integer-pixel tile matching give the history something to blend on
moving content? QRISP moving segments (the 12 of _p18_temporal.py), TAAU frames 22-29. Per frame pair, the shader's match
weight saturate(1 - |dL| / tol), tol = min(0.002 + 0.35 * 3x3 luma range, 0.07), centre sample only (an upper bound on
the shader's 21-sample match), for the previous frame (a) unaligned (P19), (b) shifted per 16x16 tile by the integer
offset in [-R, R]^2 with the least mean |dL| (SAD), (c) warped by the engine motion vectors (bicubic; the P19 oracle),
(d) shifted per tile by the engine vector rounded to integers. Reported: mean match weight over all pixels and over the
10% highest-contrast pixels (where the added shimmer is), and the share of tiles whose best offset is non-zero.
usage: python _p20_tilematch.py out.json [R]"""
import json, sys
from pathlib import Path
import torch, torch.nn.functional as F
from _th_eval import segments, FIRST
from _v2_temporal import grid
from _p17m3_engine_mv import taau_frames, sample, DEV
from qrisp_train_data import SPLITS, LAST
from methods import luma

T = 16


def shift(a, dy, dx):
    H, W = a.shape
    yy = (torch.arange(H, device=a.device) + dy).clamp(0, H - 1); xx = (torch.arange(W, device=a.device) + dx).clamp(0, W - 1)
    return a[yy][:, xx]


@torch.inference_mode()
def main(out, R=4):
    cals = {}
    for split, (scenes, calf) in SPLITS.items():
        c = json.load(open(Path(__file__).parent / "research" / calf)); cals.update({s: c[s] for s in scenes})
    res = {}
    for scene, seg in list(segments("moving"))[::5]:
        fr = taau_frames(scene, seg, cals[scene], LAST - FIRST + 1); ts = [t for t in sorted(fr) if t > FIRST]
        acc = {k: [] for k in ("none", "tile", "engine", "engine_int")}; acc_hi = {k: [] for k in acc}; nz = []
        for t in ts:
            cur, prev = luma(fr[t][None])[0, 0], luma(fr[t - 1][None])[0, 0]
            H, W = cur.shape; Hc, Wc = H // T * T, W // T * T
            mx = F.max_pool2d(cur[None, None], 3, 1, 1)[0, 0]; mn = -F.max_pool2d(-cur[None, None], 3, 1, 1)[0, 0]
            tol = (0.002 + 0.35 * (mx - mn)).clamp(max=0.07)
            hi = (mx - mn) >= (mx - mn).flatten().quantile(0.9)
            def w(p): return (1 - (cur - p).abs() / tol).clamp(0, 1)
            # (b) integer tile search
            best = torch.full((Hc // T, Wc // T), 1e9, device=DEV); bo = torch.zeros(Hc // T, Wc // T, 2, device=DEV, dtype=torch.long)
            for dy in range(-R, R + 1):
                for dx in range(-R, R + 1):
                    sad = F.avg_pool2d((cur - shift(prev, dy, dx))[:Hc, :Wc].abs()[None, None], T)[0, 0]
                    better = sad < best - 1e-9
                    best = torch.where(better, sad, best); bo[better] = torch.tensor([dy, dx], device=DEV)
            nz.append(float((bo.abs().sum(-1) > 0).float().mean()))
            tiled = prev.clone()
            X, Y, valid = grid(scene, seg, t, cals[scene], H, W)
            eng = sample(prev[None], X, Y)[0]
            tiled_e = prev.clone()
            yy, xx = torch.meshgrid(torch.arange(H, device=DEV), torch.arange(W, device=DEV), indexing="ij")
            for i in range(Hc // T):
                for j in range(Wc // T):
                    sl = (slice(i * T, (i + 1) * T), slice(j * T, (j + 1) * T))
                    dy, dx = int(bo[i, j, 0]), int(bo[i, j, 1])
                    tiled[sl] = prev[(yy[sl] + dy).clamp(0, H - 1), (xx[sl] + dx).clamp(0, W - 1)]
                    ey = int(torch.round((Y[sl] - yy[sl]).mean())); ex = int(torch.round((X[sl] - xx[sl]).mean()))
                    tiled_e[sl] = prev[(yy[sl] + ey).clamp(0, H - 1), (xx[sl] + ex).clamp(0, W - 1)]
            m = torch.zeros(H, W, dtype=torch.bool, device=DEV); m[:Hc, :Wc] = True; m &= valid
            for k, p in (("none", prev), ("tile", tiled), ("engine", eng), ("engine_int", tiled_e)):
                ww = w(p); acc[k].append(float(ww[m].mean())); acc_hi[k].append(float(ww[m & hi].mean()))
        res[f"{scene}/{seg}"] = {"match": {k: sum(v) / len(v) for k, v in acc.items()},
                                  "match_top10_contrast": {k: sum(v) / len(v) for k, v in acc_hi.items()},
                                  "nonzero_tiles": sum(nz) / len(nz)}
        print(scene, seg, {k: round(v, 3) for k, v in res[f"{scene}/{seg}"]["match_top10_contrast"].items()}, "nz %.2f" % res[f"{scene}/{seg}"]["nonzero_tiles"], flush=True)
    keys = acc.keys()
    res["mean"] = {g: {k: sum(r[g][k] for r in res.values()) / len(res) for k in keys} for g in ("match", "match_top10_contrast")}
    print("mean", res["mean"])
    json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], *(int(a) for a in sys.argv[2:]))
