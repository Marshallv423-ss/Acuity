"""P19 H6, H7, H8, H10, H11 (research/P19_RESEARCH.md), spatial tests rendered natively through gpu/gpurun_p18.exe.
  h6  : fp16 correction storage (compute path) vs fp32 (X_EXACT) and vs the pixel path, on ramps with and without
        texture in SDR, scRGB, HDR10 PQ and HLG; monotonicity of pure ramps; temporal (fp16 history) vs compute on a
        static sequence.
  h7  : noise gain (luma and colour-difference parts) of FH6 dev frames + Gaussian RGB noise, chroma term on/off,
        Grain protection 0 / 0.5.
  h8  : luma leakage of the chroma term Y(on) - Y(off), and luma/colour error vs the reference (FH6 dev pairs) and vs
        sharp saturated colour edges (Oklab dE, hue error, colour-difference RMSE).
  h10 : output luma outside the input 3x3 luma range (overshoot), P16 / P18 / shock off / band off / both off, on
        real frames and FH6 pairs.
  h11 : texture kept: amplitude of a weak grating crossing a strong one (plaid), band-pass energy of an isotropic
        texture, and FH6 detail error split by reference coherence; tangent band off / tangent detail off / shock off.
Values in 8-bit code units (scRGB: of the shader's perceptual luma sqrt(Y)/(1+sqrt(Y)) per channel).
usage: python _p19_spatial.py out.json [h6 h7 h8 h10 h11]   (resumes per test)"""
import json, math, sys
from pathlib import Path
import numpy as np, torch
import torch.nn.functional as F
import _p19 as q
from candidate_ref import Controls

REC709 = np.array([0.2126, 0.7152, 0.0722], np.float32)


def q8(x):
    return (x.clamp(0, 1) * 255).round() / 255


def blur(a, s):
    r = int(3 * s + 1); k = torch.exp(-torch.arange(-r, r + 1).float() ** 2 / (2 * s * s)); k /= k.sum()
    x = F.conv2d(F.pad(a[:, None], (r, r, 0, 0), mode="replicate"), k.view(1, 1, 1, -1))
    return F.conv2d(F.pad(x, (0, 0, r, r), mode="replicate"), k.view(1, 1, -1, 1))[:, 0]


def nblur(y, s):  # numpy [..., h, w]
    t = torch.from_numpy(np.ascontiguousarray(y)).float()
    sh = t.shape
    return blur(t.reshape(-1, *sh[-2:]), s).reshape(sh).numpy()


def lum(x):
    return x @ REC709


def stat(v):
    v = np.abs(np.asarray(v, np.float64)).ravel()
    return {"mean": float(v.mean()), "p99": float(np.percentile(v, 99)), "p999": float(np.percentile(v, 99.9)), "max": float(v.max())}


def fh6(per_clip=2):
    import fh6_data
    xs, rs = zip(*[(d, r) for _, d, r in fh6_data.load("fh6_dev", per_clip)])
    return q8(torch.cat(xs)), torch.cat(rs)


# ---------------------------------------------------------------- H6
def ramps(h=128, w=1024):
    p = torch.linspace(0.02, 0.98, w).expand(h, w)
    yy, xx = torch.meshgrid(torch.arange(h).float(), torch.arange(w).float(), indexing="ij")
    tint = torch.tensor([1.0, 0.97, 0.9])[:, None, None]
    pure = (p * tint).clamp(0, 1)
    tex = p + 0.03 * torch.sin(xx * 2 * math.pi / 5.3) * torch.sin(yy * 2 * math.pi / 6.7)
    tex = tex + 0.08 * ((xx % 128) > 64).float() - 0.04
    textured = blur((tex * tint).clamp(0, 1), 0.8)
    return torch.stack((pure, textured))


def to_space(p, space):
    if space == 2:  # perceptual p -> linear scRGB per channel (the shader's luma mapping)
        r = p.clamp(0, 0.995) / (1 - p.clamp(0, 0.995)); return r * r
    return p


def perceptual(x, space):
    if space == 2:
        r = np.sqrt(np.maximum(x, 0)); return r / (1 + r)
    return x


def h6():
    out = {}
    x0 = ramps()
    xe = q.variant(X_EXACT=1)
    for space in (1, 2, 3, 4):
        # scRGB: perceptual 0.02..0.9 (+texture), i.e. linear Y up to ~150 (12,000 nits); a first run to 0.98 reached
        # Y ~ 40,000 (3 million nits), far outside any real scRGB content
        x = to_space(x0 * 0.9 if space == 2 else x0, space)
        for S in (0.8, 2.0):
            raw = q.run(x, q.P19X, "cs", S, space=space)
            ps = perceptual(q.run(x, q.P19X, "ps", S, space=space), space)
            cs = perceptual(raw, space)
            ex = perceptual(q.run(x, xe, "cs", S, space=space), space)
            t = perceptual(q.run(x[1:].expand(8, -1, -1, -1).contiguous(), q.P19X, "t", S, space=space), space)
            inp = perceptual(x.permute(0, 2, 3, 1).numpy(), space)
            row = {}
            for i, name in enumerate(("pure", "textured")):
                row[name] = {"cs_fp16_vs_fp32": stat(255 * (cs[i] - ex[i])), "cs_fp16_vs_ps": stat(255 * (cs[i] - ps[i])),
                             "cs_fp32_vs_ps": stat(255 * (ex[i] - ps[i])), "out_vs_in": stat(255 * (cs[i] - inp[i]))}
                if name == "pure":  # input strictly increasing along x: count decreasing steps of the output luma
                    for k, o in (("ps", ps[i]), ("cs", cs[i]), ("cs_fp32", ex[i])):
                        d = np.diff(lum(o), axis=1)
                        row[name][f"nonmonotone_{k}"] = int((d < -1e-6).sum())
                        row[name][f"step_max_{k}"] = float(255 * np.abs(np.diff(lum(o) - lum(inp[i]), axis=1)).max())
            row["textured"]["temporal_static_vs_cs"] = stat(255 * (t[-1] - cs[1]))
            if space == 2:
                row["textured"]["negative_channel_frac"] = float((raw[1] < 0).any(-1).mean())
            out[f"space{space} S{S}"] = row
            print(f"h6 space{space} S{S}", json.dumps({k: {kk: (vv["max"] if isinstance(vv, dict) else vv) for kk, vv in v.items()} for k, v in row.items()}), flush=True)
    return out


# ---------------------------------------------------------------- H7
def soft(x, s):
    return q8(torch.stack([blur(f, s) for f in x]))


def h7(sigma_soft=0.0):
    x, _ = fh6(2)
    if sigma_soft: x = soft(x, sigma_soft)  # sharp FH6 frames read m < 1: the chroma term is off there
    out = {}
    g = torch.Generator().manual_seed(7)
    off = q.variant(X_CHROMA=0)
    for sig in (1.0, 2.0, 4.0):
        noisy = q8(x + torch.randn(x.shape, generator=g) * (sig / 255))
        n_in = (noisy - x).permute(0, 2, 3, 1).numpy()
        for grain in (0.0, 0.5):
            for S in (0.8, 2.0):
                ctl = Controls(strength=S, grain=grain)
                row = {}
                for name, sh in (("chroma_on", q.P19X), ("chroma_off", off)):
                    n_out = q.run(noisy, sh, "ps", S, ctl=ctl) - q.run(x, sh, "ps", S, ctl=ctl)
                    li, lo = lum(n_in), lum(n_out)
                    ci, co = n_in - li[..., None], n_out - lo[..., None]
                    row[name] = {"luma_gain": float(np.sqrt((lo ** 2).mean() / (li ** 2).mean())),
                                 "colour_gain": float(np.sqrt((co ** 2).mean() / (ci ** 2).mean()))}
                out[f"sigma{sig} grain{grain} S{S}"] = row
                print(f"h7 sigma{sig} grain{grain} S{S}", json.dumps(row), flush=True)
    return out


# ---------------------------------------------------------------- H8
def srgb_lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4)


def oklab(c):
    l = srgb_lin(np.clip(c, 0, 1))
    M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]])
    M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099], [0.0259040371, 0.7827717662, -0.8086757660]])
    return np.cbrt(l @ M1.T) @ M2.T


def colour_errors(o, r):
    lo, lr = oklab(o), oklab(r)
    de = np.linalg.norm(lo - lr, axis=-1)
    cr = np.hypot(lr[..., 1], lr[..., 2]); m = cr > 0.04
    dh = np.abs(np.angle(np.exp(1j * (np.arctan2(lo[..., 2], lo[..., 1]) - np.arctan2(lr[..., 2], lr[..., 1])))))
    co, cref = o - lum(o)[..., None], r - lum(r)[..., None]
    return {"dE_ok_mean": float(de.mean()), "hue_err_deg_chromatic": float(np.degrees(dh[m]).mean()) if m.any() else 0.0,
            "colour_diff_rmse_codes": float(255 * np.sqrt(((co - cref) ** 2).mean())), "luma_rmse_codes": float(255 * np.sqrt(((lum(o) - lum(r)) ** 2).mean()))}


def colour_edges(n=256):
    pairs = [((0.9, 0.1, 0.1), (0.1, 0.8, 0.8)), ((0.1, 0.1, 0.9), (0.9, 0.9, 0.1)), ((0.1, 0.8, 0.1), (0.8, 0.1, 0.8)), ((0.9, 0.5, 0.1), (0.2, 0.3, 0.6))]
    yy, xx = torch.meshgrid(torch.arange(n).float(), torch.arange(n).float(), indexing="ij")
    refs = []
    for a, b in pairs:
        stripes = ((xx // 24) % 2 == 0) ^ (((yy - n / 2) ** 2 + (xx - n / 2) ** 2) < (n / 3.3) ** 2)
        refs.append(torch.where(stripes, torch.tensor(a)[:, None, None], torch.tensor(b)[:, None, None]))
    ref = torch.stack(refs)
    # anti-aliased sharp reference (4x supersampled box) and its blurred, quantized input
    ref = F.avg_pool2d(F.interpolate(ref, scale_factor=4, mode="nearest"), 4)
    return q8(torch.stack([blur(r, 1.2) for r in ref])), ref


def h9():
    """Shock-side decisions under slow motion: dark disc drifting 0.05 / 0.2 px per frame over real frames (and the
    sharp disc alone on grey), spatial path. On the edge ring (|r - R| < 4 px): RMS frame-to-frame output change / input
    change (amp), and the p99.9 of |output change| - |input change| (codes): flips of a discontinuous decision show as
    output jumps much larger than the input's change."""
    fr = q.frames8()
    bases = {"fh6": fr[0], "dawnwalker": fr[3][:, :480, :640], "grey": torch.full((3, 480, 640), 0.6)}
    shaders = {"P16": Path("baselines/AcuityP16.fx").resolve(), "P18": q.P19X, "noShock": q.variant(X_SHOCK=0), "noTband": q.variant(X_TBAND=0)}
    out = {}
    for bname, a in bases.items():
        _, h, w = a.shape
        yy, xx = torch.meshgrid(torch.arange(h).float(), torch.arange(w).float(), indexing="ij")
        r2 = min(h, w) / 6
        for v in (0.05, 0.2):
            seq = []
            for t in range(16):
                d = ((yy - h / 2) ** 2 + (xx - (w / 2 + v * t)) ** 2).sqrt()
                cov = (r2 + 0.5 - d).clamp(0, 1)
                seq.append(a * (1 - cov) + 0.1 * cov)
            x = q8(torch.stack(seq))
            ring = (((yy - h / 2) ** 2 + (xx - w / 2) ** 2).sqrt() - r2).abs().numpy() < 4
            di = np.abs(np.diff(lum(x.permute(0, 2, 3, 1).numpy()), axis=0))[:, ring]
            for S in (0.8, 2.0):
                row = {}
                for name, sh in shaders.items():
                    do = np.abs(np.diff(lum(q.run(x, sh, "ps", S)), axis=0))[:, ring]
                    row[name] = {"amp": float(np.sqrt((do ** 2).mean() / (di ** 2).mean())),
                                 "excess_p999": float(255 * np.percentile(do - di, 99.9)), "excess_max": float(255 * (do - di).max())}
                out[f"{bname} v{v} S{S}"] = row
                print(f"h9 {bname} v{v} S{S}", " | ".join(f"{k}: {u['amp']:.3f} {u['excess_p999']:.2f} {u['excess_max']:.2f}" for k, u in row.items()), flush=True)
    return out


def h7_csup():
    """X_CSUP=1 (chroma term with the luma term's grain / noise-floor support) vs P18 vs chroma off: colour noise gain on
    soft FH6 (blur 1.0) + noise, Grain protection 0 / 0.5; colour error vs reference on soft FH6 and colour edges."""
    x, ref = fh6(4)
    xs = soft(x, 1.0)
    shaders = {"P18": q.P19X, "csup": q.variant(X_CSUP=1), "off": q.variant(X_CHROMA=0)}
    g = torch.Generator().manual_seed(7)
    out = {}
    ce_x, ce_r = colour_edges()
    for S in (0.8, 2.0):
        for sig in (1.0, 2.0):
            noisy = q8(xs[:6] + torch.randn(xs[:6].shape, generator=g) * (sig / 255))
            n_in = (noisy - xs[:6]).permute(0, 2, 3, 1).numpy()
            for grain in (0.0, 0.5):
                ctl = Controls(strength=S, grain=grain); row = {}
                for name, sh in shaders.items():
                    n_out = q.run(noisy, sh, "ps", S, ctl=ctl) - q.run(xs[:6], sh, "ps", S, ctl=ctl)
                    ci, co = n_in - lum(n_in)[..., None], n_out - lum(n_out)[..., None]
                    row[name] = float(np.sqrt((co ** 2).mean() / (ci ** 2).mean()))
                out[f"noise sigma{sig} grain{grain} S{S}"] = row
                print(f"h7_csup noise sigma{sig} grain{grain} S{S}", json.dumps(row), flush=True)
        for setname, (xx, rr) in (("fh6_dev_blur1.0", (xs, ref)), ("colour_edges", (ce_x, ce_r))):
            r = rr.permute(0, 2, 3, 1).numpy()
            row = {name: colour_errors(q.run(xx, sh, "ps", S), r) for name, sh in shaders.items()}
            out[f"{setname} S{S}"] = row
            print(f"h7_csup {setname} S{S}", json.dumps(row), flush=True)
    return out


def h7_soft():
    return {f"blur{s}": h7(s) for s in (1.0, 1.5)}


def h8_soft():
    x, ref = fh6(4)
    return h8({f"fh6_dev_blur{s}": (soft(x, s), ref) for s in (1.0, 1.5)})


def h8(sets=None):
    out = {}
    off = q.variant(X_CHROMA=0)
    sets = sets or {"fh6_dev": fh6(4), "colour_edges": colour_edges()}
    for setname, (x, ref) in sets.items():
        r = ref.permute(0, 2, 3, 1).numpy(); xi = x.permute(0, 2, 3, 1).numpy()
        for S in (0.8, 1.5, 2.0):
            on, of = q.run(x, q.P19X, "ps", S), q.run(x, off, "ps", S)
            dc = on - of
            act = np.abs(dc).max(-1) > 0.5 / 255
            leak = lum(on) - lum(of)
            row = {"active_fraction": float(act.mean()),
                   "luma_leak_codes": stat(255 * leak[act]) if act.any() else None,
                   "leak_over_change": float(np.abs(leak[act]).sum() / (np.abs(dc[act]).max(-1).sum() + 1e-20)) if act.any() else None,
                   "input": colour_errors(xi, r), "chroma_on": colour_errors(on, r), "chroma_off": colour_errors(of, r)}
            out[f"{setname} S{S}"] = row
            print(f"h8 {setname} S{S}", json.dumps(row), flush=True)
    return out


# ---------------------------------------------------------------- H10
def maxmin3(y):
    t = torch.from_numpy(y)[:, None]
    p = F.pad(t, (1, 1, 1, 1), mode="replicate")
    return F.max_pool2d(p, 3, 1)[:, 0].numpy(), (-F.max_pool2d(-p, 3, 1))[:, 0].numpy()


def h10():
    out = {}
    fr = q.frames8()
    sets = {"frames8_fh6": torch.stack(fr[:3]), "frames8_dawnwalker": torch.stack([f[:, :480, :640] for f in fr[3:]]), "fh6_dev": fh6(2)[0]}
    shaders = {"P16": Path("baselines/AcuityP16.fx").resolve(), "P18": q.P19X, "noShock": q.variant(X_SHOCK=0),
               "noTband": q.variant(X_TBAND=0), "noShock_noTband": q.variant(X_SHOCK=0, X_TBAND=0)}
    for sname, x in sets.items():
        y = lum(x.permute(0, 2, 3, 1).numpy()); hi, lo = maxmin3(y)
        for S in (0.8, 2.0):
            row = {}
            for name, sh in shaders.items():
                o = lum(q.run(x, sh, "ps", S))
                ex = 255 * np.maximum(o - hi, lo - o).clip(0)
                row[name] = {"frac_over_0p5": float((ex > 0.5).mean()), "frac_over_2": float((ex > 2).mean()),
                             "excess_p999": float(np.percentile(ex, 99.9)), "excess_max": float(ex.max()),
                             "excess_sum_per_px": float(ex.mean())}
            out[f"{sname} S{S}"] = row
            print(f"h10 {sname} S{S}", " | ".join(f"{k}: {v['frac_over_0p5']:.4f} {v['excess_p999']:.2f} {v['excess_max']:.1f}" for k, v in row.items()), flush=True)
    return out


# ---------------------------------------------------------------- H11
def fit_amp(y, fx, fy):
    """amplitude of the sinusoid of spatial frequency (fx, fy) cycles/px in y [h, w] (interior least squares)."""
    h, w = y.shape; m = 16
    yy, xx = np.mgrid[m:h - m, m:w - m].astype(np.float64)
    ph = 2 * np.pi * (fx * xx + fy * yy)
    A = np.stack([np.ones_like(ph).ravel(), np.sin(ph).ravel(), np.cos(ph).ravel()], 1)
    c = np.linalg.lstsq(A, y[m:h - m, m:w - m].ravel(), rcond=None)[0]
    return float(np.hypot(c[1], c[2]))


def plaids(n=256):
    yy, xx = torch.meshgrid(torch.arange(n).float(), torch.arange(n).float(), indexing="ij")
    cfg = []  # (strong freq, weak freq): strong at 0 deg, period 7; weak at 60 / 90 deg, period 4.5 / 6
    for ang, per in ((90, 4.5), (60, 4.5), (90, 6.0), (30, 6.0)):
        s = (1 / 7.0, 0.0); a = math.radians(ang); wk = (math.cos(a) / per, math.sin(a) / per)
        cfg.append((s, wk))
    refs = []
    for s, wk in cfg:
        v = 0.5 + 0.25 * torch.sin(2 * math.pi * (s[0] * xx + s[1] * yy)) + 0.06 * torch.sin(2 * math.pi * (wk[0] * xx + wk[1] * yy))
        refs.append(v.expand(3, n, n))
    ref = torch.stack(refs)
    return q8(torch.stack([blur(r, 1.0) for r in ref])), ref, cfg


def iso_texture(n=256, seed=3):
    g = torch.Generator().manual_seed(seed)
    w = torch.randn(4, 1, n, n, generator=g)
    band = blur(w[:, 0], 0.7) - blur(w[:, 0], 2.0)
    band = 0.5 + band / band.std() * 0.08
    ref = band[:, None].expand(-1, 3, -1, -1).clamp(0, 1)
    return q8(torch.stack([blur(r, 1.0) for r in ref])), ref


def coherence(y, s=1.5):
    gx = np.gradient(y, axis=-1); gy = np.gradient(y, axis=-2)
    jxx, jyy, jxy = nblur(gx * gx, s), nblur(gy * gy, s), nblur(gx * gy, s)
    tr = jxx + jyy; d = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2)
    return d / (tr + 1e-6)


def h11():
    out = {}
    shaders = {"P16": Path("baselines/AcuityP16.fx").resolve(), "P18": q.P19X, "noTband": q.variant(X_TBAND=0),
               "noTdetail": q.variant(X_TDETAIL=0), "noShock": q.variant(X_SHOCK=0)}
    px, pref, cfg = plaids()
    tx, tref = iso_texture()
    fx, fref = fh6(4)
    yr = lum(fref.permute(0, 2, 3, 1).numpy()); coh = coherence(yr)
    bp = lambda y: nblur(y, 0.6) - nblur(y, 1.8)
    for S in (0.8, 1.6, 2.0):
        row = {}
        for name, sh in shaders.items():
            po = lum(q.run(px, sh, "ps", S)); pr = lum(pref.permute(0, 2, 3, 1).numpy()); pi = lum(px.permute(0, 2, 3, 1).numpy())
            weak = [fit_amp(po[i], *c[1]) / fit_amp(pr[i], *c[1]) for i, c in enumerate(cfg)]
            strong = [fit_amp(po[i], *c[0]) / fit_amp(pr[i], *c[0]) for i, c in enumerate(cfg)]
            if name == "P16":
                row["input"] = {"plaid_weak_amp_rel_ref": [fit_amp(pi[i], *c[1]) / fit_amp(pr[i], *c[1]) for i, c in enumerate(cfg)],
                                "plaid_strong_amp_rel_ref": [fit_amp(pi[i], *c[0]) / fit_amp(pr[i], *c[0]) for i, c in enumerate(cfg)]}
            to = lum(q.run(tx, sh, "ps", S)); tr_ = lum(tref.permute(0, 2, 3, 1).numpy())
            fo = lum(q.run(fx, sh, "ps", S))
            e = bp(fo) - bp(yr)
            hi, lo_ = coh > 0.6, coh < 0.3
            row[name] = {"plaid_weak_amp_rel_ref": weak, "plaid_strong_amp_rel_ref": strong,
                         "iso_band_energy_rel_ref": float(np.sqrt((bp(to) ** 2).mean() / (bp(tr_) ** 2).mean())),
                         "iso_band_rmse_codes": float(255 * np.sqrt(((bp(to) - bp(tr_)) ** 2).mean())),
                         "fh6_band_rmse_coherent": float(255 * np.sqrt((e[hi] ** 2).mean())),
                         "fh6_band_rmse_incoherent": float(255 * np.sqrt((e[lo_] ** 2).mean())),
                         "fh6_band_energy_rel_ref_incoherent": float(np.sqrt((bp(fo)[lo_] ** 2).mean() / (bp(yr)[lo_] ** 2).mean())),
                         "fh6_rmse_codes": float(255 * np.sqrt(((fo - yr) ** 2).mean()))}
        out[f"S{S}"] = row
        print(f"h11 S{S}", json.dumps(row), flush=True)
    return out


# ---------------------------------------------------------------- H13a: scRGB additive shift on saturated colours
def uv(rgb):  # CIE 1976 u'v' of linear Rec.709 RGB
    X = rgb @ np.array([0.4124, 0.3576, 0.1805]); Y = rgb @ np.array([0.2126, 0.7152, 0.0722]); Z = rgb @ np.array([0.0193, 0.1192, 0.9505])
    d = X + 15 * Y + 3 * Z + 1e-9
    return np.stack((4 * X / d, 9 * Y / d), -1), Y


def h13_scrgb():
    """FH6 dev frames linearized to scRGB at paper white 1 (80 nits) and 3 (240 nits): output channels pushed below 0
    and chromaticity change |du'v'| of the scRGB path, vs the SDR path on the same frames (its output linearized)."""
    x, _ = fh6(2)
    out = {}
    lin = torch.from_numpy(srgb_lin(x.numpy())).float()
    for S in (0.8, 2.0):
        sdr = srgb_lin(q.run(x, q.P19X, "ps", S))
        uv_in, Y_in = uv(lin.permute(0, 2, 3, 1).numpy().astype(np.float64))
        uv_s, _ = uv(sdr.astype(np.float64))
        lit = Y_in > 0.002
        row = {"sdr": {"duv_p99": float(np.percentile(np.linalg.norm(uv_s - uv_in, axis=-1)[lit], 99)),
                       "duv_p999": float(np.percentile(np.linalg.norm(uv_s - uv_in, axis=-1)[lit], 99.9))}}
        for white in (1.0, 3.0):
            o = q.run(lin * white, q.P19X, "ps", S, space=2).astype(np.float64) / white
            uv_o, Y_o = uv(o)
            duv = np.linalg.norm(uv_o - uv_in, axis=-1)[lit]
            neg = o.min(-1) < 0
            row[f"scrgb_white{white}"] = {"neg_frac": float(neg.mean()),
                                          "neg_rel_Y_p99_of_neg": float(np.percentile(-o.min(-1)[neg] / np.maximum(Y_o[neg], 1e-6), 99)) if neg.any() else 0.0,
                                          "duv_p99": float(np.percentile(duv, 99)), "duv_p999": float(np.percentile(duv, 99.9))}
        out[f"S{S}"] = row
        print(f"h13_scrgb S{S}", json.dumps(row), flush=True)
    return out


def h13_scrgb_fix():
    """P18 vs X_SCRGB=1 (no channel pushed below 0) vs X_SCRGB=2 (luminance gain) on FH6 dev pairs in scRGB (paper
    white 1 and 3): chromaticity change, negative channels, and error vs the linearized reference: perceptual luma
    RMSE, band-pass detail RMSE, mean |du'v'| on lit pixels; the SDR path on the same frames for comparison."""
    x, ref = fh6(4)
    out = {}
    lin = torch.from_numpy(srgb_lin(x.numpy())).float()
    rl = srgb_lin(ref.permute(0, 2, 3, 1).numpy()).astype(np.float64)
    uv_r, Y_r = uv(rl); uv_in, Y_in = uv(lin.permute(0, 2, 3, 1).numpy().astype(np.float64))
    lit = (Y_r > 0.002) & (Y_in > 0.002)
    pl = lambda Y: np.sqrt(np.maximum(Y, 0)) / (1 + np.sqrt(np.maximum(Y, 0)))
    bp = lambda y: nblur(y, 0.6) - nblur(y, 1.8)

    def metrics(o):
        u, Y = uv(o)
        return {"neg_frac": float((o.min(-1) < 0).mean()),
                "duv_in_p99": float(np.percentile(np.linalg.norm(u - uv_in, axis=-1)[lit], 99)),
                "duv_in_p999": float(np.percentile(np.linalg.norm(u - uv_in, axis=-1)[lit], 99.9)),
                "duv_ref_mean": float(np.linalg.norm(u - uv_r, axis=-1)[lit].mean()),
                "pl_rmse_codes": float(255 * np.sqrt(((pl(Y) - pl(Y_r)) ** 2).mean())),
                "pl_band_rmse_codes": float(255 * np.sqrt(((bp(pl(Y)) - bp(pl(Y_r))) ** 2).mean())),
                "pl_change_rms_codes": float(255 * np.sqrt(((pl(Y) - pl(Y_in)) ** 2).mean()))}
    shaders = {"P18": q.P19X, "floor": q.variant(X_SCRGB=1), "gain": q.variant(X_SCRGB=2)}
    for S in (0.8, 2.0):
        row = {"input": metrics(lin.permute(0, 2, 3, 1).numpy().astype(np.float64)),
               "sdr_path": metrics(srgb_lin(q.run(x, q.P19X, "ps", S)).astype(np.float64))}
        for white in (1.0, 3.0):
            for name, sh in shaders.items():
                row[f"{name} w{white}"] = metrics(q.run(lin * white, sh, "ps", S, space=2).astype(np.float64) / white)
        out[f"S{S}"] = row
        print(f"h13_scrgb_fix S{S}", json.dumps(row), flush=True)
    return out


def h13_scrgb_cap():
    """X_SCRGB=3 (gain capped at 2x, rest additive) vs 2 (pure gain) vs P18: the h13_scrgb_fix metrics, plus colour noise
    gain on a dark scene (FH6 frames x0.02 in scRGB, + Gaussian noise 0.0005 per channel)."""
    x, ref = fh6(4)
    lin = torch.from_numpy(srgb_lin(x.numpy())).float()
    shaders = {"P18": q.P19X, "gain": q.variant(X_SCRGB=2), "gain_cap2": q.variant(X_SCRGB=3)}
    g = torch.Generator().manual_seed(11)
    dark = lin[:4] * 0.02; noisy = (dark + torch.randn(dark.shape, generator=g) * 5e-4).clamp(min=0)
    n_in = (noisy - dark).permute(0, 2, 3, 1).numpy()
    out = {}
    for S in (0.8, 2.0):
        row = {}
        for name, sh in shaders.items():
            o = q.run(lin, sh, "ps", S, space=2).astype(np.float64)
            u, _ = uv(o); u0, Y0 = uv(lin.permute(0, 2, 3, 1).numpy().astype(np.float64)); lit = Y0 > 0.002
            n_out = q.run(noisy, sh, "ps", S, space=2) - q.run(dark, sh, "ps", S, space=2)
            ci, co = n_in - lum(n_in)[..., None], n_out - lum(n_out)[..., None]
            row[name] = {"neg_frac": float((o.min(-1) < 0).mean()),
                         "duv_in_p999": float(np.percentile(np.linalg.norm(u - u0, axis=-1)[lit], 99.9)),
                         "dark_luma_noise_gain": float(np.sqrt((lum(n_out) ** 2).mean() / (lum(n_in) ** 2).mean())),
                         "dark_colour_noise_gain": float(np.sqrt((co ** 2).mean() / (ci ** 2).mean()))}
        out[f"S{S}"] = row
        print(f"h13_scrgb_cap S{S}", json.dumps(row), flush=True)
    return out


if __name__ == "__main__":
    dst = Path(sys.argv[1]); tests = sys.argv[2:] or ["h6", "h7", "h8", "h10", "h11"]
    res = json.load(open(dst)) if dst.exists() else {}
    for t in tests:
        if t in res: continue
        res[t] = globals()[t]()
        json.dump(res, open(dst, "w"), indent=1)
