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
    for sg in (1.0, 1.5):
        for a in (0.5, 1.0, 2.0, 4.0):
            for k in (0.0, 1.0):
                c[f"Band s{sg} a{a} k{k}"] = (lambda sg, a, k: lambda x: p9_proto.band(x, a, sg, k))(sg, a, k)
    for m0, tau in ((0.75, 0.5), (1.0, 0.5), (1.0, 0.25)):
        for S in (0.8, 1.6):
            c[f"P9w {m0},{tau} S{S}"] = (lambda S, m0, tau: lambda x: p9_proto.p9(x, S, 1.875, 0.2, m0, tau))(S, m0, tau)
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
    if split in ("dev", "val", "test"):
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
        for family, name, x in inputs: yield "bsds_" + family, x.cuda(), truth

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
