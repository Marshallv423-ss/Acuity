"""Phase 9: matched-intensity evaluation. For every method x strength: effective intensity = mid-band (0.10-0.30
cycles/px) luma amplitude gain over the input; HF gain (0.40-0.50) as noise/alias amplification; fidelity vs the
reference (detail RMSE, LPIPS, PSNR, gradient RMSE). Usage: python _p9_pareto.py <split: dev|val|bsds_val> <out> [names...]
-> research/claude_p9_pareto_<split>.json"""
import json, sys, torch
import torch.nn.functional as F
import candidate_ref as cr
from candidate_ref import Controls, spatial
from native_baselines import Setting, batch
from restoration_metrics import ImageMetrics
from methods import luma
from common import q8
SHIP_BAND = cr.BAND
cr.BAND = None  # P8 baselines; P9 prototypes add their own band term; 'Ship' rows use the mirror's BAND

def gauss(x, s):
    r = int(3 * s + 0.5); t = torch.arange(-r, r + 1, device=x.device, dtype=x.dtype)
    k = torch.exp(-t * t / (2 * s * s)); k = k / k.sum()
    x = F.pad(x, (r, r, 0, 0), mode="replicate"); x = F.conv2d(x, k.view(1, 1, 1, -1).expand(x.shape[1], 1, 1, -1), groups=x.shape[1])
    x = F.pad(x, (0, 0, r, r), mode="replicate"); return F.conv2d(x, k.view(1, 1, -1, 1).expand(x.shape[1], 1, -1, 1), groups=x.shape[1])
def usm(s, a): return lambda x: (x + a * (x - gauss(x, s))).clamp(0, 1)
def native(name, vals): return lambda x: batch(Setting(name, vals), torch.cat((x, torch.ones_like(x[:, :1])), 1)).to(x.device)[:, :3]
def acuity(fast=False, fit=None, **ctl):
    def fn(x):
        if fast == 2 or not fit: return spatial(x, Controls(**ctl), fast)
        old = cr.FITS[fast]
        cr.FITS[fast] = tuple(fit.get(k, v) for k, v in zip(("k1", "k2", "k3", "freq", "base", "ratio_min", "transition", "margin", "peaks", "grain"), old))
        try: return spatial(x, Controls(**ctl), fast)
        finally: cr.FITS[fast] = old
    return fn

def candidates():
    import p9_proto
    c = {"Input": lambda x: x}
    def ship(S, fast):
        def f(x):
            cr.BAND = SHIP_BAND
            try: return spatial(x, Controls(strength=S), fast)
            finally: cr.BAND = None
        return f
    for S in (0.8, 1.6):
        for fast, tn in ((False, "HQ"), (True, "Fast")):
            c[f"Ship {tn} S{S}"] = ship(S, fast)
            c[f"P8 {tn} S{S}"] = (lambda S, fast: lambda x: spatial(x, Controls(strength=S), fast))(S, fast)
        c[f"Ship Lite S{S}"] = ship(S, 2)
    for sg in (1.0, 1.5):
        for a in (0.5, 1.0, 2.0, 4.0):
            for k in (0.0, 1.0):
                c[f"Band s{sg} a{a} k{k}"] = (lambda sg, a, k: lambda x: p9_proto.band(x, a, sg, k))(sg, a, k)
    for m0, tau in ((0.75, 0.5), (1.0, 0.5), (1.0, 0.25)):
        for S in (0.8, 1.6):
            c[f"P9w {m0},{tau} S{S}"] = (lambda S, m0, tau: lambda x: p9_proto.p9(x, S, 1.875, 0.2, m0, tau))(S, m0, tau)
    def stab(st, band):
        def f(x):
            cr.BAND = SHIP_BAND if band else None
            try: return spatial(x, Controls(stability=st), False)
            finally: cr.BAND = None
        return f
    for S in (0.8, 1.6):
        for K in (3.0, 4.0):
            c[f"H17g K{K} S{S}"] = (lambda S, K: lambda x: p9_proto.lite9(x, S, K, True))(S, K)
            c[f"H17c K{K} S{S}"] = (lambda S, K: lambda x: p9_proto.lite9(x, S, K, True, kern="quad4"))(S, K)
            c[f"H17n K{K} S{S}"] = (lambda S, K: lambda x: p9_proto.lite9(x, S, K, False))(S, K)
    for rho, k in ((0.5, 1.875), (0.5, 2.5), (1.0, 2.5), (1.0, 3.0), (1.0, 3.5), (1.0, 4.0), (1.25, 4.0), (1.25, 4.5)):
        for S in (0.8, 1.6):
            c[f"H19 r{rho} k{k} S{S}"] = (lambda S, rho, k: lambda x: p9_proto.p9(x, S, k, nfm=3, rho=rho))(S, rho, k)
    def h21(S, k, mode):  # H21: pooled limiter attenuation (candidate_ref.LIMIT_POOL)
        def f(x):
            cr.BAND, cr.LIMIT_POOL, cr.LIMIT_MODE = SHIP_BAND, k, mode
            try: return spatial(x, Controls(strength=S), False)
            finally: cr.BAND, cr.LIMIT_POOL, cr.LIMIT_MODE = None, 0, "max"
        return f
    for S in (0.8, 1.2, 1.6, 2.4, 4.0):
        c[f"Ship HQ s{S}"] = ship(S, False)
        for k, mode in ((1, "max1"), (1, "max"), (1, "rms"), (2, "rms")):
            c[f"H21 {mode}{k} S{S}"] = h21(S, k, mode)
    def h22(S, m0, tau, fast=False):  # H22: later-opening or no softness switch (candidate_ref.GATE_OPEN)
        def f(x):
            cr.BAND, cr.GATE_OPEN = SHIP_BAND, (m0, tau)
            try: return spatial(x, Controls(strength=S), fast)
            finally: cr.BAND, cr.GATE_OPEN = None, (0.5, 0.5)
        return f
    for S in (0.4, 0.8, 1.2, 1.6, 2.4):
        for m0, tau in ((0.75, 0.5), (1.0, 0.5), (99.0, 1.0)):
            c[f"H22 {m0},{tau} S{S}"] = h22(S, m0, tau)
    for S in (0.4,):
        c[f"Ship HQ s{S}"] = ship(S, False)
    def h23(S, sg):  # H23: Gaussian band kernel (candidate_ref.BAND_SIGMA)
        def f(x):
            cr.BAND, cr.BAND_SIGMA = SHIP_BAND, sg
            try: return spatial(x, Controls(strength=S), False)
            finally: cr.BAND, cr.BAND_SIGMA = None, None
        return f
    for S in (0.4, 0.8, 1.2, 1.6):
        for sg in (0.8, 1.0, 1.2):
            c[f"H23 g{sg} S{S}"] = h23(S, sg)
    def h24(S, c0, pw, fast=False):  # H24 (W1/W16): band gain tapered by local contrast (candidate_ref.BAND_CONTRAST)
        def f(x):
            cr.BAND, cr.BAND_CONTRAST = SHIP_BAND, (c0, pw)
            try: return spatial(x, Controls(strength=S), fast)
            finally: cr.BAND, cr.BAND_CONTRAST = None, None
        return f
    def pinwheel(p, q, b, g):  # H25: 4 bilinear fetches at (p, q) and its 90-degree rotations + the 4 axis taps
        import numpy as np
        K = np.zeros((5, 5)); K[2, 2] = 1 - b - g
        for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1)): K[y + 2, x + 2] += b / 4
        for px, py in ((p, q), (-q, p), (-p, -q), (q, -p)):
            x0, y0 = int(np.floor(px)), int(np.floor(py)); fx, fy = px - x0, py - y0
            for dx, dy, w in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
                K[y0 + dy + 2, x0 + dx + 2] += g * w / 4
        return K
    def h25(S, K):
        def f(x):
            cr.BAND, cr.LITE_KERNEL = SHIP_BAND, K
            try: return spatial(x, Controls(strength=S), 2)
            finally: cr.BAND, cr.LITE_KERNEL = None, None
        return f
    K25 = {"pin125": pinwheel(0.125, 1.25, -0.7301, 1.3413), "pin": pinwheel(1.5, -0.5, 0.0835, 0.5581)}
    for S in (0.4, 0.8, 1.2, 1.6, 2.4, 4.0):
        for kn, K in K25.items(): c[f"H25 {kn} Lite S{S}"] = h25(S, K)
    for S in (0.8, 1.2, 1.6, 2.4):
        for c0 in (0.10, 0.15, 0.25, 0.35, 0.5):
            c[f"H24 c{c0} HQ S{S}"] = h24(S, c0, 2); c[f"H24 c{c0} Lite S{S}"] = h24(S, c0, 2, 2)
        c[f"Ship Lite s{S}"] = ship(S, 2)
    for st in (0.0, 0.73, 1.0):
        c[f"Stab P9 {st}"] = stab(st, True); c[f"Stab P8 {st}"] = stab(st, False)
    for S in (0.8, 1.6):
        for lm in (0.1, 0.25, 0.5):
            c[f"H16m{lm} S{S}"] = (lambda S, lm: lambda x: p9_proto.p9(x, S, nfm=3, lim_margin=lm))(S, lm)
        c[f"H16r5 S{S}"] = (lambda S: lambda x: p9_proto.p9(x, S, nfm=3, range5=True))(S)
        c[f"H16r5m0.25 S{S}"] = (lambda S: lambda x: p9_proto.p9(x, S, nfm=3, range5=True, lim_margin=0.25))(S)
    for beta in (0.25, 0.5, 0.75):
        for S in (0.8, 1.6):
            c[f"H18 b{beta} S{S}"] = (lambda S, beta: lambda x: p9_proto.p9(x, S, nfm=3, beta=beta))(S, beta)
    for nfm in (2, 3):
        for k in (1.875, 2.5):
            for S in (0.8, 1.6):
                c[f"P9n{nfm} k{k} S{S}"] = (lambda S, k, nfm: lambda x: p9_proto.p9(x, S, k, nfm=nfm))(S, k, nfm)
    for S in (0.4, 0.8, 1.2, 1.6, 2.4, 4.0):
        for k in (1.25, 1.875):
            c[f"P9 k{k} S{S}"] = (lambda S, k: lambda x: p9_proto.p9(x, S, k))(S, k)
    for a in (0.5, 1.0, 2.0):
        for sp in (0.8, 1.6):
            for md in ("add", "switch"):
                c[f"Ad {md} s{sp} a{a}"] = (lambda a, sp, md: lambda x: p9_proto.adapt(x, sp, a, 0.2, md))(a, sp, md)
    for q in (0.2, 0.3, 0.4):
        for a in (0.5, 1.0, 2.0):
            for b in (0.0, 0.25):
                c[f"B9 q{q} a{a} b{b}"] = (lambda q, a, b: lambda x: p9_proto.band(x, a, kappa=0.0, b=b, q=q))(q, a, b)
    for s in (0.4, 0.8):
        for a in (0.5, 1.0, 2.0):
            for sg in (1.0, 1.5):
                c[f"Hyb s{s} a{a} g{sg}"] = (lambda s, a, sg: lambda x: p9_proto.hybrid(x, s, a, sg))(s, a, sg)
    for s in (0.8, 1.6, 2.4, 3.2, 4.0): c[f"P8 HQ s{s}"] = acuity(strength=s)
    for s in (0.8, 2.0, 4.0): c[f"P8 Lite s{s}"] = acuity(2, strength=s)
    for s in (0.25, 0.5, 0.75): c[f"P8 HQ stab0 s{s}"] = acuity(strength=s, stability=0.0)
    for a in (0.25, 0.5, 1.0): c[f"USM1.0 a{a}"] = usm(1.0, a)
    for a in (0.25, 0.5, 1.0): c[f"USM1.5 a{a}"] = usm(1.5, a)
    def usmy(sg, a, lim=False):  # H20: luma-only USM (additive luma shift, RGB-cube clamp), optional 3x3 range limit
        def f(x):
            y = cr.perceptual_luma(x[:, :3], 1)
            d = a * (y - gauss(y, sg))
            if lim:
                p_ = F.pad(y, (1, 1, 1, 1), mode="replicate"); H, W = y.shape[-2:]
                nb = torch.stack([p_[:, :, 1 + dy:1 + dy + H, 1 + dx:1 + dx + W] for dy in (-1, 0, 1) for dx in (-1, 0, 1)], 0)
                d = torch.minimum(torch.maximum(d, nb.amin(0) - y), nb.amax(0) - y)
            rgb = x[:, :3]
            d = torch.minimum(torch.maximum(d, -rgb.amin(1, keepdim=True)), 1 - rgb.amax(1, keepdim=True))
            return (rgb + d).clamp(0, 1)
        return f
    for a in (0.25, 0.5, 0.75):
        c[f"USMY1.0 a{a}"] = usmy(1.0, a); c[f"USMYL1.0 a{a}"] = usmy(1.0, a, True)
    for s in (0.25, 0.5, 1.0): c[f"AMD CAS {s}"] = native("AMD CAS", (s,))
    for s in (1.0, 0.5, 0.0): c[f"RCAS {s}"] = native("RCAS", (s, False))
    for s in (0.25, 0.5, 1.0): c[f"NIS {s}"] = native("NIS", (s,))
    for s in (0.35, 0.65, 1.25): c[f"LumaSharpen {s}"] = native("LumaSharpen", (s, 0.035, 1, 1.0))
    for s in (0.5, 1.0, 2.0): c[f"AdaptiveSharpen {s}"] = native("AdaptiveSharpen", (s,))
    for s in (0.5, 1.0, 2.0): c[f"Original {s}"] = native("Original Acuity", (s,))
    return c

def spec_power(y, lo, hi):
    y = y - y.mean(dim=(-2, -1), keepdim=True)
    h, w = y.shape[-2:]
    win = torch.hann_window(h, device=y.device)[:, None] * torch.hann_window(w, device=y.device)[None]
    P = torch.fft.fft2(y * win).abs() ** 2
    fy = torch.fft.fftfreq(h, device=y.device)[:, None]; fx = torch.fft.fftfreq(w, device=y.device)[None]
    r = (fx ** 2 + fy ** 2).sqrt(); m = (r >= lo) & (r < hi)
    return P[..., m].sum(-1)

def data(split):
    if split == "dlss_test":  # Dawnwalker DLSS Balanced vs DLAA, 1440p, dlss_data.py
        import dlss_data
        for key, d, r in dlss_data.load(split): yield key.split("/")[1], d.cuda(), r.cuda()
    elif split in ("srgd_test", "srgd_holdout"):  # SRGD UE renders, 540p bicubic x2 vs 1080p, srgd_data.py (pre-registered in P17_RESEARCH.md)
        import srgd_data
        for key, d, r in srgd_data.load(split): yield key.split("/")[1], d.cuda(), r.cuda()
    elif split in ("gameir_test", "gameir_train"):  # GameIR SR (CARLA), 720p Lanczos-3 x2 vs 1440p render, gameir_data.py (pre-registered in P17_RESEARCH.md)
        import gameir_data
        for key, d, r in gameir_data.load(split): yield key.split("/")[1], d.cuda(), r.cuda()
    elif split in ("cap_dev", "cap_test"):  # owner game captures, upscaler output vs native, owner_capture_data.py (pre-registered in P17_RESEARCH.md)
        import owner_capture_data
        for key, d, r in owner_capture_data.load(split): yield key.split("/")[1], d.cuda(), r.cuda()
    elif split in ("qrisp_train", "qrisp_train2"):  # QRISP training scenes through arm_data's TAAU vs Enhanced 1080p, qrisp_train_data.py (cycle PS fresh validation)
        import qrisp_train_data
        for key, d, r in qrisp_train_data.load(split): yield key.split("/")[1], d.cuda(), r.cuda()
    elif split == "qrisp_test":  # QRISP test scenes, DLSS 2.2 / FSR 1.2 vs 2160p-MSAA reference, qrisp_data.py (pre-registered in P17_RESEARCH.md)
        import qrisp_data
        for key, d, r in qrisp_data.load(split): yield key.split("/")[1], d.cuda(), r.cuda()
    elif split == "arm_nss":  # Arm Bistro, NSS output vs native reference, arm_data.py (pre-registered in P17_RESEARCH.md)
        import arm_data
        for key, d, r in arm_data.load_nss(split): yield key.split("/")[1], d.cuda(), r.cuda()
    elif split.startswith("fh6"):  # FH6 (FSR 4.1.1 vs native TAA), fh6_data.py
        import fh6_data
        for key, d, r in fh6_data.load(split, 8): yield key.split("/")[1][:7], d.cuda(), r.cuda()
    elif split in ("qrisp_fresh", "gameir_fresh"):  # P22 fresh held-out (fresh_data.py; pre-registered in P22_RESEARCH.md)
        import fresh_data
        for key, d, r in fresh_data.load(split): yield key.split("/")[1], d.cuda(), r.cuda()
    elif split in ("splat_dev", "splat_test"):
        import p9_data
        for key, d, r in p9_data.load(split, 4): yield key.split("/", 1)[1], d.cuda(), r.cuda()
    elif split in ("dev", "val", "test", "fresh"):
        import p9_data
        for key, d, r in p9_data.load(split, 2): yield key.split("/")[0], d.cuda(), r.cuda()
    elif split == "indep":  # Kodak/Urban100, frozen independent degradations (indep_data.py); TAA kept separate
        from indep_data import datasets
        ids, truth, inputs = datasets(); truth = truth.cuda()
        for family, name, x in inputs:
            yield "indep_" + ("taa8" if name == "taa8" else family), x.cuda(), truth
    else:
        from benchmark_spatial import datasets
        ids, truth, inputs = datasets("val", 16); truth = truth.cuda()
        for family, name, x in inputs: yield "bsds_" + ("taa" if name == "taa" else family), x.cuda(), truth

@torch.inference_mode()
def main(split, out, names=None):
    m = ImageMetrics("cuda", dists=False)
    cands = candidates()
    if names: cands = {k: v for k, v in cands.items() if any(k.startswith(n) for n in names)}
    rows = {}
    for grp, x, ref in data(split):
        lx = luma(x)[:, 0]
        pin_mid, pin_hf = spec_power(lx, 0.10, 0.30), spec_power(lx, 0.40, 0.50)
        for name, fn in cands.items():
            y = q8(fn(x)[:, :3].clamp(0, 1))
            ly = luma(y)[:, 0]
            s = m.score(y, ref)
            r = {k: float(torch.as_tensor(s[k]).float().mean()) for k in ("lpips", "psnr", "detail_rmse", "gradient_rmse", "texture_db")}
            r["g_mid"] = float((spec_power(ly, 0.10, 0.30) / pin_mid).sqrt().mean())
            r["g_hf"] = float((spec_power(ly, 0.40, 0.50) / pin_hf).sqrt().mean())
            s2 = s
            r["oor"] = float(torch.as_tensor(s["out_of_range"]).float().mean())
            r["change_rms"] = float(1000 * (ly - lx).square().mean().sqrt())
            rows.setdefault(grp, {}).setdefault(name, []).append(r)
        print(grp, "done", flush=True)
    res = {g: {n: {k: sum(r[k] for r in v) / len(v) for k in v[0]} for n, v in d.items()} for g, d in rows.items()}
    json.dump(res, open(out, "w"), indent=1)
    for g, d in res.items():
        print("==", g)
        for n, v in sorted(d.items(), key=lambda kv: kv[1]["g_mid"]):
            print(f"{n:22s} gmid {v['g_mid']:.3f} ghf {v['g_hf']:.3f} det {v['detail_rmse']:.2f} lp {v['lpips']:.4f} psnr {v['psnr']:.2f} chg {v['change_rms']:.1f} oor {v['oor']:.2f}")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:] or None)
