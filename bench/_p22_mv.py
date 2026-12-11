"""P22 MV2 (from _p21_mvoracle.py): reprojection variants. mvC bicubic (= MV1), mvN nearest, mvB bilinear, mvH bicubic
with the history half-life x 0.5 where the motion exceeds 0.5 px, mvT bicubic with the match tolerance x 0.5. P21 MV1 ceiling test: would motion-compensated history make the noise-aware temporal rules (T11) usable?
Mirror temporal model (candidate_ref.sequence arithmetic: P20 growth rule, cross-neighbourhood match) on QRISP TAAU
sequences; the previous luma and correction are either used in place (as the shader) or warped with the engine motion
vectors (oracle; outside the frame = no history). Variants: S (spatial, no history), P20, P20mv, T11, T11mv (T11: match
tolerance + 5.66 n, pull radius + 8.49 n, growth within 8.49 n blended; n = regional noise floor, as P21x nt/nr/ng300).
Per segment and Strength: amp (temporal error along motion / input, as _p18_temporal), lpips / dists of the last frame
vs the native reference, g_mid, stale = mean |output - spatial output| over frames (codes).
usage: python _p21_mvoracle.py out.json moving|still"""
import json, sys
from pathlib import Path
import torch
import candidate_ref as cr, _p9_pareto
cr.BAND = _p9_pareto.SHIP_BAND
from candidate_ref import Controls
from qrisp_train_data import SPLITS, LAST, _paths, _png
from _p17m3_engine_mv import taau_frames, sample, DEV
from _v2_temporal import grid, TOL
from _th_eval import segments, START, FIRST
from _p9_pareto import spec_power
from restoration_metrics import ImageMetrics
from methods import luma
from common import q8

SS, MS = (0.8, 1.6, 2.4), 16.7
VARIANTS = ("S", "P20", "mvC", "mvN", "mvB", "mvH", "mvT")
import torch.nn.functional as F


def warp(img, X, Y, mode):
    H, W = img.shape[-2:]
    g = torch.stack(((X + 0.5) / W * 2 - 1, (Y + 0.5) / H * 2 - 1), -1)[None]
    return F.grid_sample(img[None], g, mode=mode, padding_mode="border", align_corners=False)[0]


def run(frames, ts, grids, S, variant):
    ctl = Controls(strength=S); outs = {}; prev = None
    for t in ts:
        img = frames[t][None]
        c, delta, conf, span, nb, upper, lower = cr.analyze(img, ctl)
        if variant != "S" and prev is not None:
            pl, pd = prev
            valid = torch.ones_like(c, dtype=torch.bool)
            fast = None
            if variant.startswith("mv"):
                X, Y, ok = grids[t]
                mode = {"mvN": "nearest", "mvB": "bilinear"}.get(variant, "bicubic")
                pl = warp(pl[0], X, Y, mode)[None]; pd = warp(pd[0], X, Y, mode)[None]; valid = ok[None, None]
                H, W = c.shape[-2:]
                yy, xx = torch.meshgrid(torch.arange(H, device=c.device, dtype=torch.float32), torch.arange(W, device=c.device, dtype=torch.float32), indexing="ij")
                fast = ((X - xx).square() + (Y - yy).square()).sqrt()[None, None] > 0.5
            t4 = cr.taps(pl, 1)
            change = (c - pl).abs()
            for cur, p in zip(nb, (t4(0, -1), t4(0, 1), t4(-1, 0), t4(1, 0))):
                change = torch.maximum(change, (cur - p).abs())
            noise = cr.regional(img, 1)[1] if variant.startswith("T11") else 0.0
            tol = (0.002 + 0.35 * span).clamp(max=0.07) + 5.66 * noise
            if variant == "mvT": tol = tol * 0.5
            match = (1 - change / tol).clamp(0, 1) * valid
            hl = (70.77 * 0.65 * match).clamp_min(1e-3)
            if variant == "mvH": hl = torch.where(fast, hl * 0.5, hl)
            weight = torch.exp2(-MS / hl)
            radius = (0.0015 + 0.16 * span).clamp(max=0.032) + 8.49 * noise
            grows = (pd * delta > 0) & (pd.abs() < delta.abs())
            if variant.startswith("T11"):
                weight = torch.where(grows, weight * (1 - (delta.abs() - pd.abs()) / (8.49 * noise + 1e-6)).clamp(0, 1), weight)
            else:
                weight = torch.where(grows, torch.zeros_like(weight), weight)
            delta = (delta + weight * (pd - delta).clamp(-radius, radius)).clamp(-lower, upper)
        d16 = cr.half_toward_zero(delta)
        prev = (cr.half_toward_zero(c), d16)
        outs[t] = q8(cr.apply(img, c, d16, d16, 1, 0).clamp(0, 1))[0]
    return outs


@torch.inference_mode()
def main(out, kind):
    cals = {}
    for split, (scenes, calf) in SPLITS.items():
        c = json.load(open(Path(__file__).parent / "research" / calf)); cals.update({s: c[s] for s in scenes})
    res = json.load(open(out)) if Path(out).exists() else {}
    m = ImageMetrics("cuda", dists=True)
    L = lambda a: luma(a[None])[0, 0]
    for scene, seg in list(segments(kind))[::10 if kind == "moving" else 1]:
        key = f"{scene}/{seg}"
        if key in res: continue
        fr = taau_frames(scene, seg, cals[scene], LAST - START + 1); ts = sorted(fr)
        H, W = fr[LAST].shape[-2:]
        ref = _png(_paths(scene, seg, LAST)["ref"]).to(DEV)[None]
        grids = {t: grid(scene, seg, t, cals[scene], H, W) for t in ts[1:]}
        if kind == "still":
            pair = lambda a, t: a[t - 1]
        else:
            pair = lambda a, t: sample(a[t - 1], grids[t][0], grids[t][1])
        sc_ts = [t for t in ts if t >= FIRST][1:]
        din = {t: L(fr[t]) - L(pair(fr, t)) for t in sc_ts}
        msk = {t: din[t].abs() < TOL for t in sc_ts}
        if kind != "still":
            for t in sc_ts: msk[t] &= grids[t][2]
        rms = lambda d: float(torch.cat([d[t][msk[t]] for t in sc_ts]).square().mean().sqrt())
        e_in = rms(din); pin = spec_power(luma(fr[LAST][None])[:, 0], 0.10, 0.30)
        rows = {}; spatial = {}
        for v in VARIANTS:
            for S in SS:
                ys = run(fr, ts, grids, S, v)
                if v == "S": spatial[S] = ys
                sc = m.score(ys[LAST][None], ref)
                rows[f"{v} S{S}"] = {"amp": rms({t: L(ys[t]) - L(pair(ys, t)) for t in sc_ts}) / e_in,
                                     "lpips": float(torch.as_tensor(sc["lpips"]).float().mean()),
                                     "dists": float(torch.as_tensor(sc["dists"]).float().mean()),
                                     "g_mid": float((spec_power(luma(ys[LAST][None])[:, 0], 0.10, 0.30) / pin).sqrt()),
                                     "stale": float(sum((ys[t] - spatial[S][t]).abs().mean() for t in sc_ts) / len(sc_ts)) * 255}
        res[key] = {"e_in_codes": e_in * 255, "rows": rows}
        print(key, " | ".join(f"{v}: amp {rows[f'{v} S1.6']['amp']:.3f} lp {rows[f'{v} S1.6']['lpips']:.4f} g {rows[f'{v} S1.6']['g_mid']:.3f} stale {rows[f'{v} S1.6']['stale']:.3f}" for v in VARIANTS), flush=True)
        json.dump(res, open(out, "w"), indent=0)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
