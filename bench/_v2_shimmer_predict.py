"""Diagnosis (cycle TQ follow-up, no method selected): can single-frame features predict where P16 adds temporal error?
QRISP training scenes, 3 segments per scene, frames 22-29, P16 at Strength 0.8 (default). Per counted pixel:
target = |e_out| - |e_in| (extra frame-to-warped-frame error P16 adds); features from the current input frame:
grad (gradient magnitude), span (3x3 range), nyq (P16's |near| / span), hp (local RMS of the 0.35-0.5 c/px band, 5x5),
corr (|P16 correction|), coh (structure-tensor coherence). Read-out per feature: Spearman rho with the target, and the
share of the total added error energy inside the top 10% / 25% of pixels ranked by the feature.
usage: python _v2_shimmer_predict.py"""
import json
from pathlib import Path
import numpy as np, torch
import torch.nn.functional as F
import qrisp_train_data as qt
from qrisp_train_data import SPLITS, LAST
from _p17m3_engine_mv import taau_frames, sample, DEV
from _v2_temporal import grid, FIRST, TOL
import ng_proto as ng
import candidate_ref as cr
from methods import luma
from common import q8


def feats(x):
    y = cr.perceptual_luma(x[None], 1)
    t = ng.taps(y, 1)
    nb = torch.stack([t(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)])
    span = nb.amax(0) - nb.amin(0)
    gx, gy = (t(1, 0) - t(-1, 0)) / 2, (t(0, 1) - t(0, -1)) / 2
    grad = (gx * gx + gy * gy).sqrt()
    near = 0.25 * (t(1, 0) + t(-1, 0) + t(0, 1) + t(0, -1)) - y
    nyq = (near.abs() / (span + 1e-3)).clamp(0, 1)
    hpb = ng.gblur(y, 0.5) - ng.gblur(y, 0.9)
    hp = F.avg_pool2d(F.pad(hpb.square(), (2, 2, 2, 2), mode="replicate"), 5, 1).sqrt()
    jxx, jyy, jxy = (ng.gblur(v, 1.5) for v in (gx * gx, gy * gy, gx * gy))
    coh = (((jxx - jyy) ** 2 + 4 * jxy ** 2).sqrt() / (jxx + jyy + 1e-8)).clamp(0, 1)
    return {"grad": grad, "span": span, "nyq": nyq, "hp": hp, "coh": coh}


def rank(v): return np.argsort(np.argsort(v)).astype(np.float64)


@torch.inference_mode()
def main():
    p16 = ng.p15(0.8); F_, T_ = {k: [] for k in ("grad", "span", "nyq", "hp", "coh", "corr")}, []
    for split in ("qrisp_train", "qrisp_train2"):
        scenes, calf = SPLITS[split]
        cal = json.load(open(Path(__file__).parent / "research" / calf))
        dup = qt.duplicates(split) if split != "qrisp_train" else {}
        for scene in scenes:
            segs = [g for g in qt.segments(scene) if g not in dup.get(scene, {})]
            for seg in sorted({segs[int(round(i * (len(segs) - 1) / 2))] for i in range(3)}):
                fr = taau_frames(scene, seg, cal[scene], LAST - FIRST + 1); ts = sorted(fr); H, W = fr[LAST].shape[-2:]
                ys = {t: q8(p16(fr[t][None])[:, :3].clamp(0, 1))[0] for t in ts}
                for t in ts[1:]:
                    X, Y, ok = grid(scene, seg, t, cal[scene], H, W)
                    ex = luma((fr[t] - sample(fr[t - 1], X, Y))[None])[0, 0]
                    ey = luma((ys[t] - sample(ys[t - 1], X, Y))[None])[0, 0]
                    msk = ok & (ex.abs() < TOL)
                    msk[:8] = False; msk[-8:] = False; msk[:, :8] = False; msk[:, -8:] = False
                    idx = torch.nonzero(msk.flatten())[:, 0]; idx = idx[torch.randperm(len(idx), device=idx.device)[:20000]]
                    fs = feats(fr[t]); fs["corr"] = (luma(ys[t][None]) - luma(fr[t][None]))[0].abs()
                    for k in F_: F_[k].append(fs[k].flatten()[idx].cpu().numpy())
                    T_.append((ey.abs() - ex.abs()).flatten()[idx].cpu().numpy())
                print(scene, seg, flush=True)
    tgt = np.concatenate(T_); rt = rank(tgt); add = np.clip(tgt, 0, None) ** 2
    out = {"n": int(len(tgt)), "mean_added_abs": float(tgt.mean())}
    for k, v in F_.items():
        v = np.concatenate(v); rho = float(np.corrcoef(rank(v), rt)[0, 1]); o = np.argsort(-v)
        sh = {f"top{q}": float(add[o[:int(len(v) * q / 100)]].sum() / add.sum()) for q in (10, 25)}
        out[k] = {"spearman": rho, **sh}
        print(f"{k:5s} rho {rho:+.3f}  share of added error energy in top10% {sh['top10']:.2f}  top25% {sh['top25']:.2f}")
    json.dump(out, open(Path(__file__).parent / "research" / "claude_v2_shimmer_predict.json", "w"), indent=1)


if __name__ == "__main__":
    main()
