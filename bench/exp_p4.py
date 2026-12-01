"""Phase 4 (Claude): severity-conditioned HQ prototypes. Regional ratio R (64 px cells, as the shader) drives
strength and optionally kernel shape, Nyquist protection and peak allowance. Torch only; score on train/val.
Usage: python exp_p4.py [split] [count] [group]"""
import sys, json
import torch
import candidate_ref as cr
from candidate_ref import Controls, FITS, effective, perceptual_luma, apply, hq_overlap_ratio, slope_cue
from methods import taps
from spatial_models import EPS, luma_features
from common import q8
from restoration_probes import noise_probes, texture_probes, amplitude, signal_std
from methods import luma


def cell_field(rgb, space=1, smooth=0, k=1):
    """Per-pixel bilinear-interpolated regional ratio R (same sampling as the shader)."""
    q = slope_cue(rgb, space)
    n, _, h, w = q.shape
    t = taps(q, 1)
    ov = tv = 0
    for (lx, ly), (rx, ry) in (((-1, 0), (1, 0)), ((0, -1), (0, 1))):
        a, b = q - t(lx, ly), t(rx, ry) - q
        ov = ov + torch.where(a * b > 0, torch.minimum(a.abs(), b.abs()), torch.zeros_like(a))
        tv = tv + a.abs() + b.abs()
    mask = torch.zeros(8, 8, device=q.device)
    for row, col in cr.SAMPLES:
        mask[row, col] = 1
    bh, bw = (h + 7) // 8, (w + 7) // 8
    ch, cw = (bh + 7) // 8, (bw + 7) // 8
    mask = mask.repeat(bh, bw)[:h, :w]
    stats = torch.cat((2 * ov * tv ** (k - 1) * mask, tv ** k * mask), 1)
    stats = torch.nn.functional.pad(stats, (0, 64 * cw - w, 0, 64 * ch - h))
    cells = torch.nn.functional.avg_pool2d(stats, 64, divisor_override=1)
    if smooth:
        k = 2 * smooth + 1
        cells = torch.nn.functional.avg_pool2d(torch.nn.functional.pad(cells, (smooth,) * 4), k, 1, divisor_override=1)
    R = cells[:, :1] / cells[:, 1:].clamp_min(1e-6 ** k)
    cell_field.tv = cells[:, 1:]
    return R, (h, w, ch, cw)


def noise_floor(rgb, space=1, mode="min", sites=True):
    """Per-cell noise floor: per 8x8 block mean |2x2 checker| (cue channel), then min (or power mean) over blocks."""
    q = slope_cue(rgb, space)
    n, _, h, w = q.shape
    p = torch.nn.functional.pad(q, (0, 1, 0, 1), mode="replicate")
    chk = (p[..., :-1, :-1] - p[..., :-1, 1:] - p[..., 1:, :-1] + p[..., 1:, 1:]).abs()
    bh, bw = (h + 7) // 8, (w + 7) // 8
    ch, cw = (bh + 7) // 8, (bw + 7) // 8
    if sites:  # quads at the 4 block sites: g0 covers (x-1..x, y-1..y), g1 covers (x..x+1, y..y+1)
        mask = torch.zeros(8, 8, device=q.device)
        for row, col in cr.SAMPLES:
            mask[max(row - 1, 0), max(col - 1, 0)] = 1
            mask[row, col] = 1
        mask = mask.repeat(bh, bw)[:h, :w]
    else:
        mask = torch.ones(h, w, device=q.device)
    st = torch.cat((chk * mask, mask.expand_as(chk)), 1)
    st = torch.nn.functional.pad(st, (0, 8 * bw - w, 0, 8 * bh - h))
    blk = torch.nn.functional.avg_pool2d(st, 8, divisor_override=1)
    bmean = blk[:, :1] / blk[:, 1:].clamp_min(1)
    big = torch.full((n, 1, 8 * ch, 8 * cw), float("inf") if mode == "min" else float("nan"), device=q.device)
    big[..., :bh, :bw] = bmean
    if mode == "min":
        return -torch.nn.functional.max_pool2d(-big, 8)
    pw = float(mode)  # power mean with negative exponent over valid blocks
    v = torch.nan_to_num((big.clamp_min(1e-4)) ** pw, nan=0.0)
    cnt = torch.nn.functional.avg_pool2d((~big.isnan()).float(), 8, divisor_override=1)
    return (torch.nn.functional.avg_pool2d(v, 8, divisor_override=1) / cnt.clamp_min(1)) ** (1 / pw)


def upsample(cellmap, geo):
    h, w, ch, cw = geo
    dev = cellmap.device
    u = (torch.arange(w, device=dev, dtype=torch.float32) + 0.5) / 64 - 0.5
    v = (torch.arange(h, device=dev, dtype=torch.float32) + 0.5) / 64 - 0.5
    u0, v0 = u.floor(), v.floor()
    fu, fv = (u - u0).view(1, 1, 1, w), (v - v0).view(1, 1, h, 1)
    x0, x1 = u0.long().clamp(0, cw - 1), (u0.long() + 1).clamp(0, cw - 1)
    y0, y1 = v0.long().clamp(0, ch - 1), (v0.long() + 1).clamp(0, ch - 1)
    g = lambda yy, xx: cellmap[:, :, yy][:, :, :, xx]
    return torch.lerp(torch.lerp(g(y0, x0), g(y0, x1), fu), torch.lerp(g(y1, x0), g(y1, x1), fu), fv)


DEFAULT = dict(slope=4.0, pivot=0.45, lo=0.5, hi=2.0, kshape=None, sev_lo=0.45, sev_hi=0.65,
               nyq_relax=0.0, peak_sev=0.0, margin_sev=0.0, stab=None, limit=True, conf=None, margin_add=0.0, fsel=None, peak_tex=0.0, map="lin", smooth=0, noise=None, glob=None, tvk=1, rsmooth=0, guard=None, rmed=False, evid="wide", flatten=False)


def analyze_x(rgb, controls=Controls(), o=None, space=1):
    o = {**DEFAULT, **(o or {})}
    y = perceptual_luma(rgb, space)
    feature = luma_features(y, 2, "overlap-wide")
    c, lo, hi, dx, dy, diag, _, _, far, coarse, ratio = feature
    if o["evid"] == "wide":
        ratio = hq_overlap_ratio(slope_cue(rgb, space))
    else:
        from exp_spatial import TRIPLETS_SPARSE
        trip = {"sparse": TRIPLETS_SPARSE, "3x3": TRIPLETS_SPARSE[:6], "cross": [TRIPLETS_SPARSE[1], TRIPLETS_SPARSE[4]]}[o["evid"]]
        qq = slope_cue(rgb, space); tt = taps(qq, 2); ov_ = tot_ = 0
        for l_, m_, r_ in trip:
            a_, b_ = tt(*m_) - tt(*l_), tt(*r_) - tt(*m_)
            ov_ = ov_ + torch.where(a_ * b_ > 0, torch.minimum(a_.abs(), b_.abs()), torch.zeros_like(a_))
            tot_ = tot_ + a_.abs() + b_.abs()
        ratio = 2 * ov_ / (tot_ + len(trip) / 2 * EPS)
    span = hi - lo
    k1, k2, k3, freq, base, ratio_min, transition, margin, peaks, grain = FITS[False]
    strength, stability, grain_adjust, margin_adjust = effective(controls)
    Rc, geo = cell_field(rgb, space, o["smooth"], o["tvk"])
    if o["map"] == "exp":
        mcell = torch.exp(o["slope"] * (Rc - o["pivot"])).clamp(o["lo"], o["hi"])
    else:
        mcell = (1 + o["slope"] * (Rc - o["pivot"])).clamp(o["lo"], o["hi"])
    scell = ((Rc - o["sev_lo"]) / (o["sev_hi"] - o["sev_lo"])).clamp(0, 1)
    if o["rsmooth"]:
        F_ = torch.nn.functional
        r = o["rsmooth"]
        valid = (cell_field.tv > 1e-12).float()
        num = F_.avg_pool2d(F_.pad(Rc * valid, (r,) * 4), 2 * r + 1, 1, divisor_override=1)
        cnt = F_.avg_pool2d(F_.pad(valid, (r,) * 4), 2 * r + 1, 1, divisor_override=1)
        Rs = num / cnt.clamp_min(1)
        if o["rmed"]:  # median of the valid cells in the (2r+1)^2 neighbourhood (replicate-padded at the frame edge)
            ok = cell_field.tv > o.get("valid", 0.0)
            Rn = torch.where(ok, Rc, torch.full_like(Rc, o["pivot"]))  # flat cells are neutral
            Rp = F_.pad(Rn, (r,) * 4, mode="replicate")
            patches = F_.unfold(Rp, 2 * r + 1)
            Rs = patches.median(1).values.view_as(Rc)
        ms = (1 + o["slope"] * (Rs - o["pivot"])).clamp(o["lo"], o["hi"])
        if o["guard"] is not None:  # (slope, pivot) on the cell's own ratio
            mg_ = (1 + o["guard"][0] * (Rc - o["guard"][1])).clamp(o["lo"], o["hi"])
            ms = torch.minimum(ms, torch.where(valid > 0, mg_, ms))
        mcell = ms
    if o["glob"] is not None:
        g = o["glob"]  # p (power), slope, pivot, lo, hi, combine
        pool = g.get("pool", "tvk")
        den = cell_field.tv
        if pool == "cellmean":
            wts = (den > 1e-12).float()
        elif pool == "cellroot":
            wts = den ** (1.0 / o["tvk"])
        else:
            wts = den
        Rg = ((wts * Rc.clamp_min(0.05) ** g["p"]).sum((2, 3), keepdim=True) / wts.sum((2, 3), keepdim=True)) ** (1 / g["p"])
        o["_Rg"] = Rg
        mg = (1 + g["slope"] * (Rg - g["pivot"])).clamp(g["lo"], g["hi"])
        if g["combine"] == "min":
            mcell = torch.minimum(mcell, mg)
        elif g["combine"] == "global":
            mcell = mg.expand_as(mcell)
    m = upsample(mcell, geo)
    if o["flatten"]:
        m = m.mean((2, 3), keepdim=True).expand_as(m)
    o["_m"] = m
    sev = upsample(scell, geo)
    if o["kshape"] is not None:  # (kN, kD, kF) at sev = 1; blend from the fitted kernel at sev = 0
        k1 = k1 + sev * (o["kshape"][0] - k1)
        k2 = k2 + sev * (o["kshape"][1] - k2)
        k3 = k3 + sev * (o["kshape"][2] - k3)
    confidence = ((ratio - ratio_min) / transition).clamp(0, 1)
    if o["conf"] is not None:
        confidence = torch.full_like(confidence, o["conf"])
    if o["stab"] is not None:
        stability = o["stab"]
    near = 0.5 * (dx + dy)
    nyquist = (near.abs() / ((EPS + span) * freq)).clamp(0, 1)
    if o["fsel"] is not None:  # frequency-selective: protect only where far/near ~ 4cos^2(pi f) is small (f near Nyquist)
        q_thr, q_w = o["fsel"]
        q = far * near / (near.square() + 1e-7)
        risk = ((q_thr - q) / q_w).clamp(0, 1)
        nyquist = nyquist * risk
    stab = stability * (1 - o["nyq_relax"] * sev)
    gain = (strength * m) * (1 - stab * nyquist) * (base + (1 - base) * confidence)
    t = taps(y, 1)
    n, s, w, e = t(0, -1), t(0, 1), t(-1, 0), t(1, 0)
    support = 1.0
    if o["noise"] is not None:
        kappa, mode = o["noise"][:2]
        nf = upsample(noise_floor(rgb, space, mode), geo)
        o["_nf"] = nf
        edge = 0.25 * ((e - w).abs() + (s - n).abs())
        g2 = (kappa * nf).square()
        support = edge.square() / (edge.square() + g2 + 1e-10)
    amount = gain * support * (k1 * near + k2 * diag + k3 * far)
    extra = (margin + margin_adjust + o["margin_add"] + o["margin_sev"] * sev) * span
    ne, nw, se, sw = t(1, -1), t(-1, -1), t(1, 1), t(-1, 1)
    peak_up = torch.maximum(torch.maximum(c - torch.maximum(w, e), c - torch.maximum(n, s)),
                            torch.maximum(c - torch.maximum(nw, se), c - torch.maximum(ne, sw)))
    peak_dn = torch.maximum(torch.maximum(torch.minimum(w, e) - c, torch.minimum(n, s) - c),
                            torch.maximum(torch.minimum(nw, se) - c, torch.minimum(ne, sw) - c))
    scale = 1.0 / (cr.PEAK_GATE * span + EPS)
    pconf = torch.maximum(confidence, o["peak_sev"] * sev)
    if o["peak_tex"] and o["fsel"] is not None:
        pconf = torch.maximum(pconf, o["peak_tex"] * (1 - risk) * (near.abs() / ((EPS + span) * freq)).clamp(0, 1))
    allowance = peaks * pconf * far.abs()
    upper = (hi - c) + extra + allowance * (peak_up * scale).clamp(0, 1) + EPS
    lower = (c - lo) + extra + allowance * (peak_dn * scale).clamp(0, 1) + EPS
    normalized = (amount / torch.where(amount >= 0, upper, lower)).square()
    delta = amount * torch.rsqrt((1 + normalized.square()).sqrt()) if o["limit"] else amount
    return c, delta, confidence


def model(o=None, controls=Controls()):
    def fn(x):
        c, d, conf = analyze_x(x[:, :3], controls, o)
        return torch.cat((apply(x[:, :3], c, d, conf, 1, 0), x[:, 3:]), 1)
    return fn


_fam = {}
FKEYS = ("lpips", "detail_rmse", "low_detail_rmse", "texture_db", "out_of_range", "gradient_rmse")


def famscore(fn, split="val", count=20):
    from exp_spatial import setup
    from benchmark_spatial import evaluate
    truth, inputs, metrics, ref = setup(split, count)
    with torch.no_grad():
        res = evaluate(fn, truth, inputs, metrics)
    fam = {}
    for key, d in res.items():
        f = key.split("/")[0]
        for k in FKEYS:
            fam.setdefault(f, {}).setdefault(k, []).extend(float(v) for v in d[k])
    return {f: {k: sum(v) / len(v) for k, v in d.items()} for f, d in fam.items()}, res


_probe = {}


def probes(fn):
    if not _probe:
        _probe["noise"] = noise_probes()
        _probe["tex"] = texture_probes()
    rows, waves, target, src = _probe["tex"]
    tt = amplitude(target, waves)
    with torch.no_grad():
        amp = (amplitude(q8(fn(src)), waves) / tt).tolist()
        g = [signal_std(q8(fn(nn[None]))[0], luma) / signal_std(nn, luma) for k, l, s, nn in _probe["noise"] if k == "luma"]
    return {"noise_gain": max(g), "tex": [round(a, 3) for (cc, oo), a in zip(rows, amp) if oo == "horizontal"]}


if __name__ == "__main__":
    from exp_spatial import score, fmt
    split = sys.argv[1] if len(sys.argv) > 1 else "val"
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    group = sys.argv[3] if len(sys.argv) > 3 else "a"
    G = {
        "a": {
            "shipping": {},
            "nyq .5": {"nyq_relax": 0.5}, "nyq 1": {"nyq_relax": 1.0},
            "peak .5": {"peak_sev": 0.5}, "peak 1": {"peak_sev": 1.0},
            "nyq1 peak1": {"nyq_relax": 1.0, "peak_sev": 1.0},
            "kshape sev": {"kshape": (3.07, 0.25, -0.75)},
        },
    }
    out = {}
    for name, o in G[group].items():
        fn = model(o)
        r = {**score(fn, split, count), **probes(fn)}
        out[name] = r
        print(fmt(name, r), "| ng", f"{r['noise_gain']:.3f}", "tex", r["tex"], flush=True)
    json.dump(out, open(f"research/claude_p4_{split}_{group}.json", "w"), indent=1)
