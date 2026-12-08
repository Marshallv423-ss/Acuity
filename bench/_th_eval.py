"""Cycle TH (pre-registered in research/P17_RESEARCH.md): temporal stabilisation candidates on QRISP TAAU sequences.
Series: P16 spatial ('P16'), shipping history T0 (Stability 0.65) / T1 (1.0), TH a (half-life cap 200 ms, radius x2),
TH b (stabilised-input correction). History runs from TAAU frame 8 at 60 fps; measurements on frames 22-29.
Per segment and strength: g_mid (frame 29 vs input), flicker amplification (still segments: unwarped; moving: warped
along engine motion), frame-29 LPIPS / DISTS vs the 1080p reference (full frame), mean |series - P16| (codes, frame 29).
usage: python _th_eval.py out.json [still|moving]   (resumes from out.json)"""
import json, sys
from pathlib import Path
import numpy as np, torch
import torch.nn.functional as F
import candidate_ref as cr
import ng_proto as ng
import qrisp_train_data as qt
from qrisp_train_data import SPLITS, LAST, _paths, _png
from _p17m3_engine_mv import taau_frames, sample, DEV
from _v2_temporal import grid, NSEG, TOL
from _p9_pareto import spec_power
from restoration_metrics import ImageMetrics
from methods import luma
from common import q8

START, FIRST, MS = 8, 22, 16.7
GRID = (0.3, 0.5, 0.8, 1.1, 1.5, 2.0, 2.6, 3.2)
STILL = (("ScifiBaseStartStop", "0011"), ("SunTemple", "0032"), ("SunTemple", "0012"))
SERIES = {"P16": None, "T0": ("hist", 0.65, 70.77, 1.0), "T1": ("hist", 1.0, 70.77, 1.0),
          "TH a": ("hist", 1.0, 200.0, 2.0), "TH b": ("stab", 1.0, 200.0, 1.0)}


def _hist_step(state, img, ctl, hmax, rmul, tsv):
    c, delta, _, span, nb, upper, lower = cr.analyze(img, ctl)
    if state is not None:
        pl, pd = state
        change = (c - pl).abs(); t = cr.taps(pl, 1)
        for cur, prev in zip(nb, (t(0, -1), t(0, 1), t(-1, 0), t(1, 0))): change = torch.maximum(change, (cur - prev).abs())
        match = (1 - change / (0.002 + 0.35 * span).clamp(max=0.07)).clamp(0, 1)
        weight = torch.exp2(-MS / (hmax * min(1, tsv) * match).clamp_min(1e-3))
        radius = (rmul * (0.0015 + 0.16 * span)).clamp(max=rmul * 0.032)
        delta = (delta + weight * (pd - delta).clamp(-radius, radius)).clamp(-lower, upper)
    pd = cr.half_toward_zero(delta)
    return (cr.half_toward_zero(c), pd), cr.apply(img, c, pd, pd)


def _stab_step(state, img, ctl, hmax, tsv):
    y = cr.perceptual_luma(img, 1)
    if state is not None:
        h = state; yh = cr.perceptual_luma(h, 1)
        lo, hi = -F.max_pool2d(-img, 3, 1, 1), F.max_pool2d(img, 3, 1, 1)
        span = (F.max_pool2d(y, 3, 1, 1) + F.max_pool2d(-y, 3, 1, 1))
        change = (y - yh).abs(); ty, th = cr.taps(y, 1), cr.taps(yh, 1)
        for d in ((0, -1), (0, 1), (-1, 0), (1, 0)): change = torch.maximum(change, (ty(*d) - th(*d)).abs())
        match = (1 - change / (0.002 + 0.35 * span).clamp(max=0.07)).clamp(0, 1)
        w = torch.exp2(-MS / (hmax * min(1, tsv) * match).clamp_min(1e-3))
        xs = img + w * (torch.minimum(torch.maximum(h, lo), hi) - img)
    else:
        xs = img
    _, delta, *_ = cr.analyze(xs, ctl)
    c, _, _, _, _, upper, lower = cr.analyze(img, ctl)
    delta = cr.half_toward_zero(delta.clamp(-lower, upper))
    return xs, cr.apply(img, c, delta, delta)


@torch.inference_mode()
def run(series, frames, S):
    """frames: dict t -> [3,H,W]; returns dict t -> quantised output for t >= FIRST."""
    cr.BAND = ng.SHIP_BAND; spec = SERIES[series]; ts = sorted(frames); out = {}; state = None
    for t in ts:
        img = frames[t][None]
        if spec is None:
            if t < FIRST: continue
            y = cr.spatial(img, cr.Controls(strength=S))
        elif spec[0] == "hist":
            state, y = _hist_step(state, img, cr.Controls(strength=S, temporal=spec[1]), spec[2], spec[3], spec[1])
        else:
            state, y = _stab_step(state, img, cr.Controls(strength=S), spec[2], spec[1])
        if t >= FIRST: out[t] = q8(y[:, :3].clamp(0, 1))[0]
    return out


def segments(kind):
    if kind == "still": return list(STILL)
    picks = []
    for split in ("qrisp_train", "qrisp_train2"):
        scenes, calf = SPLITS[split]
        cal = json.load(open(Path(__file__).parent / "research" / calf))
        dup = qt.duplicates(split) if split != "qrisp_train" else {}
        for scene in scenes:
            if split != "qrisp_train":
                j = cal[scene]["jitter"]
                if not (0.35 <= abs(j["kx_phase"]) <= 0.75 and 0.35 <= abs(j["ky_phase"]) <= 0.75): continue
            segs = [g for g in qt.segments(scene) if g not in dup.get(scene, {})]
            picks += [(scene, g) for g in sorted({segs[int(round(i * (len(segs) - 1) / max(NSEG - 1, 1)))] for i in range(NSEG)})]
    return [p for p in picks if p not in STILL]


@torch.inference_mode()
def main(out, kind):
    cals = {}
    for split, (scenes, calf) in SPLITS.items():
        c = json.load(open(Path(__file__).parent / "research" / calf)); cals.update({s: c[s] for s in scenes})
    res = json.load(open(out)) if Path(out).exists() else {}
    m = ImageMetrics("cuda", dists=True)
    L = lambda a: luma(a[None])[0, 0]
    for scene, seg in segments(kind):
        key = f"{scene}/{seg}"
        if key in res: continue
        fr = taau_frames(scene, seg, cals[scene], LAST - START + 1); ts = [t for t in sorted(fr) if t >= FIRST]
        H, W = fr[LAST].shape[-2:]
        ref = _png(_paths(scene, seg, LAST)["ref"]).to(DEV)[None]
        if kind == "still":
            pairs = {t: (lambda a, t=t: a[t - 1]) for t in ts[1:]}
        else:
            grids = {t: grid(scene, seg, t, cals[scene], H, W) for t in ts[1:]}
            pairs = {t: (lambda a, t=t: sample(a[t - 1], grids[t][0], grids[t][1])) for t in ts[1:]}
        din = {t: L(fr[t]) - L(pairs[t](fr)) for t in ts[1:]}
        msk = {t: din[t].abs() < TOL for t in ts[1:]}
        if kind != "still":
            for t in ts[1:]: msk[t] &= grids[t][2]
        rms = lambda d: float(torch.cat([d[t][msk[t]] for t in ts[1:]]).square().mean().sqrt())
        e_in = rms(din); pin = spec_power(luma(fr[LAST][None])[:, 0], 0.10, 0.30)
        base = {}; rows = {}
        for name in SERIES:
            for S in GRID:
                ys = run(name, fr, S)
                if name == "P16": base[S] = ys[LAST]
                sc = m.score(ys[LAST][None], ref)
                rows[f"{name} S{S}"] = {
                    "g_mid": float((spec_power(luma(ys[LAST][None])[:, 0], 0.10, 0.30) / pin).sqrt()),
                    "amp": rms({t: L(ys[t]) - L(pairs[t](ys)) for t in ts[1:]}) / e_in,
                    "lpips": float(torch.as_tensor(sc["lpips"]).float().mean()), "dists": float(torch.as_tensor(sc["dists"]).float().mean()),
                    "dev_p16": float((ys[LAST] - base[S]).abs().mean()) * 255}
        res[key] = {"e_in_codes": e_in * 255, "rows": rows}
        r08 = {n: rows[f"{n} S0.8"] for n in SERIES}
        print(key, f"e_in {e_in * 255:.2f}", " ".join(f"{n}:amp {v['amp']:.3f} lp {v['lpips']:.4f} d {v['dev_p16']:.2f}" for n, v in r08.items()), flush=True)
        json.dump(res, open(out, "w"), indent=0)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
