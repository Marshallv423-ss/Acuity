"""P17 candidate sets for _ng_eval.py-style evaluation (registered into ng_sets.SETS on import).
P16 = P15 output (identical quality), so the baseline series keeps the name "P15 HQ" for _ng_matched.py.
  sl   structure-aware limiting: band-term limit range blended toward the 5x5 extremes (candidate_ref.LIMIT_R5)
  d1   directional band with a noise-aware coherence gate (B1n only where oriented energy clears the noise floor)
  d2   isotropic band, correction smoothed along the edge tangent by coherence (noise/jaggy suppression on edges)"""
import math
import torch
import candidate_ref as cr
import ng_proto as ng
import ng_sets
from ng_sets import baselines, S_GRID


def with_toggles(fn, **tog):
    def f(x):
        old = {k: getattr(cr, k) for k in tog}
        for k, v in tog.items(): setattr(cr, k, v)
        try: return fn(x)
        finally:
            for k, v in old.items(): setattr(cr, k, v)
    return f


def set_sl():
    c = baselines({})
    for r in (0.5, 1.0):
        for S in S_GRID: c[f"SL r{r} S{S}"] = with_toggles(ng.p15(S), LIMIT_R5=r)
    return c


def noise_sigma(y):
    """Per-pixel noise sigma estimate from P16's regional noise floor (mean |2x2 checker| ~ 2 sigma)."""
    return 0.5 * cr.NOISE_GAIN * cr.regional(NG_X[0][:, :3], 1)[1]


NG_X = [None]  # current frame (the band hook only receives luma)


def directional_snr(k=4.0, rho=1.0, q=0.2):
    w1 = (q / 2, q / 2, 1 - 2 * q, q / 2, q / 2)
    def hp(y):
        nx, ny, coh = ng.structure(y, rho)
        t = ng.taps(y, 1)
        gx = (t(1, -1) - t(-1, -1)) + 2 * (t(1, 0) - t(-1, 0)) + (t(1, 1) - t(-1, 1))
        gy = (t(-1, 1) - t(-1, -1)) + 2 * (t(0, 1) - t(0, -1)) + (t(1, 1) - t(1, -1))
        jxx, jyy, jxy = ng.gblur(gx * gx, rho), ng.gblur(gy * gy, rho), ng.gblur(gx * gy, rho)
        d = ((jxx - jyy).square() + 4 * jxy.square()).sqrt()
        s2 = noise_sigma(y).square()
        snr = d / (d + k * 12 * s2 + 1e-12)
        lp = 0
        for a, wa in zip((-2, -1, 0, 1, 2), w1): lp = lp + wa * ng.sample(y, a * nx, a * ny)
        cw = coh * snr
        return cw * (y - lp) + (1 - cw) * cr.band_highpass(y, 0.2)
    return hp


def tangent_smoothed(rho=1.0, t=0.25):
    def hp(y):
        nx, ny, coh = ng.structure(y, rho)
        b = cr.band_highpass(y, 0.2)
        sm = (1 - 2 * t) * b + t * (ng.sample(b, -ny, nx) + ng.sample(b, ny, -nx))
        return coh * sm + (1 - coh) * b
    return hp


def in_p16_x(hp, S):
    inner = ng.in_p15(hp, S)
    def f(x):
        NG_X[0] = x
        return inner(x)
    return f


def set_d1():
    c = baselines({})
    for k in (1.0, 4.0, 16.0):
        for S in S_GRID: c[f"D1 k{k} S{S}"] = in_p16_x(directional_snr(k), S)
    for S in S_GRID: c[f"B1n S{S}"] = ng.in_p15(ng.directional(), S)
    return c


def set_d2():
    c = baselines({})
    for tt in (0.25, 0.33):
        for S in S_GRID: c[f"D2 t{tt} S{S}"] = ng.in_p15(tangent_smoothed(t=tt), S)
    return c


def strength_limit(S, S0=0.8, fast=False):
    """SM: the limiter's allowance grows with Strength above S0. Because the soft limiter is homogeneous
    (delta(k*u, k*M) = k*delta(u, M)), this equals P16 at S0 with its correction scaled by S/S0. Below S0: P16."""
    if S <= S0: return ng.p15(S, fast)
    base = ng.p15(S0, fast)
    def f(x):
        d = (base(x)[:, :3] - x[:, :3]).mean(1, keepdim=True)
        return ng.apply_luma(x, (S / S0) * d)
    return f


def set_sm():
    c = baselines({})
    for S0 in (0.4, 0.8):
        for S in S_GRID: c[f"SM{S0} S{S}"] = strength_limit(S, S0)
    return c


def tangent_smoothed2(rho=1.0, t=0.33, power=1.0, reach=1.0, normal=False):
    """D2 variants: tensor scale rho, coherence power, tangent tap distance `reach`, optional normal-only profile (B1n) base."""
    base_hp = ng.directional() if normal else (lambda y: cr.band_highpass(y, 0.2))
    def hp(y):
        nx, ny, coh = ng.structure(y, rho)
        b = base_hp(y)
        sm = (1 - 2 * t) * b + t * (ng.sample(b, -reach * ny, reach * nx) + ng.sample(b, reach * ny, -reach * nx))
        c = coh ** power
        return c * sm + (1 - c) * b
    return hp


def set_d3():
    c = baselines({})
    for tag, kw in (("r0.7", dict(rho=0.7)), ("r2", dict(rho=2.0)), ("p2", dict(power=2.0)), ("t0.5", dict(t=0.5)),
                    ("reach2", dict(reach=2.0)), ("n", dict(normal=True))):
        for S in S_GRID: c[f"D3 {tag} S{S}"] = ng.in_p15(tangent_smoothed2(**kw), S)
    return c


def tangent_capped(rho=1.0, taps=((3.0, 0.33),), power=2.0, cap=1.0):
    """D7 (post-P17c, dev/val only): tangent-smoothed band term whose magnitude never exceeds cap x the pixel's own
    band term (smoothing may cancel noise but not concentrate energy onto a stroke; targets the HUD-text peak)."""
    inner = tangent_multi(rho, taps, power)
    def hp(y):
        b = cr.band_highpass(y, 0.2); m = cap * b.abs()
        return inner(y).clamp(-m, m)
    return hp


def tangent_map(rho=1.0, taps=((3.0, 0.33),), power=2.0):
    """D8: the tangent smoothing of tangent_multi applied to an arbitrary correction map (the pixel-scale detail term)."""
    def f(y, m):
        nx, ny, coh = ng.structure(y, rho)
        sm = (1 - 2 * sum(w for _, w in taps)) * m
        for dist, w in taps: sm = sm + w * (ng.sample(m, -dist * ny, dist * nx) + ng.sample(m, dist * ny, -dist * nx))
        c = coh ** power
        return c * sm + (1 - c) * m
    return f


def set_d8():
    """D8 screening: tangent-smoothed pixel-scale term alone (P16 band), and with the D7 band (cap 1.25)."""
    c = baselines({})
    for tag, taps in (("r1", ((1.0, 0.33),)), ("r2", ((2.0, 0.33),)), ("r3", ((3.0, 0.33),))):
        for S in S_GRID:
            c[f"D8 {tag} S{S}"] = with_toggles(ng.p15(S), DETAIL_HP=tangent_map(taps=taps))
    for S in S_GRID:
        c[f"D7 cap1.25 S{S}"] = ng.in_p15(tangent_capped(cap=1.25), S)
        c[f"D7+D8 r2 S{S}"] = with_toggles(ng.in_p15(tangent_capped(cap=1.25), S), DETAIL_HP=tangent_map(taps=((2.0, 0.33),)))
    return c


def set_d8b():
    """D8 refinement screening: smaller tangent weight and/or higher coherence power (restrict to strong edges)."""
    c = baselines({})
    for tag, kw in (("r2 t0.2", dict(taps=((2.0, 0.2),))), ("r2 p4", dict(taps=((2.0, 0.33),), power=4.0)),
                    ("r2 t0.2 p4", dict(taps=((2.0, 0.2),), power=4.0)), ("r2 p8", dict(taps=((2.0, 0.33),), power=8.0))):
        for S in S_GRID: c[f"D8 {tag} S{S}"] = with_toggles(ng.p15(S), DETAIL_HP=tangent_map(**kw))
    for S in S_GRID: c[f"D8 r2 S{S}"] = with_toggles(ng.p15(S), DETAIL_HP=tangent_map(taps=((2.0, 0.33),)))
    return c


def set_d9():
    """D7 (capped tangent band) combined with D8 (tangent-smoothed pixel-scale term), two D8 strengths."""
    c = baselines({})
    for S in S_GRID:
        band = ng.in_p15(tangent_capped(cap=1.25), S)
        c[f"D7 cap1.25 S{S}"] = band
        c[f"D7+D8 r2 S{S}"] = with_toggles(band, DETAIL_HP=tangent_map(taps=((2.0, 0.33),)))
        c[f"D7+D8 soft S{S}"] = with_toggles(band, DETAIL_HP=tangent_map(taps=((2.0, 0.2),), power=4.0))
    return c


def structure_local(y, rho=None):
    """D10: structure tensor from the 3x3 Sobel gradients of the 5x5 neighbourhood only (binomial [1,2,1]/4 window
    instead of Gaussian(1)); computable inside the HQ pass without the tensor pre-pass."""
    import torch.nn.functional as F
    t = ng.taps(y, 1)
    gx = (t(1, -1) - t(-1, -1)) + 2 * (t(1, 0) - t(-1, 0)) + (t(1, 1) - t(-1, 1))
    gy = (t(-1, 1) - t(-1, -1)) + 2 * (t(0, 1) - t(0, -1)) + (t(1, 1) - t(1, -1))
    k = torch.tensor([0.25, 0.5, 0.25], device=y.device, dtype=y.dtype)
    def bl(z):
        z = F.conv2d(F.pad(z, (1, 1, 0, 0), mode="replicate"), k.view(1, 1, 1, -1))
        return F.conv2d(F.pad(z, (0, 0, 1, 1), mode="replicate"), k.view(1, 1, -1, 1))
    jxx, jyy, jxy = bl(gx * gx), bl(gy * gy), bl(gx * gy)
    d = ((jxx - jyy).square() + 4 * jxy.square()).sqrt()
    coh = (d / (jxx + jyy + 1e-10)).square()
    th = 0.5 * torch.atan2(2 * jxy, jxx - jyy)
    return th.cos(), th.sin(), coh


def local_tensor(f):
    """Run a tangent function with structure_local in place of ng.structure."""
    def g(*a):
        old = ng.structure; ng.structure = structure_local
        try: return f(*a)
        finally: ng.structure = old
    return g


def set_d10():
    """D10 screening: D7 + D8 soft with the local (in-pass) tensor vs the Gaussian(1) tensor."""
    c = baselines({})
    for S in S_GRID:
        c[f"D7+D8 soft S{S}"] = with_toggles(ng.in_p15(tangent_capped(cap=1.25), S), DETAIL_HP=tangent_map(taps=((2.0, 0.2),), power=4.0))
        c[f"local D7+D8 soft S{S}"] = with_toggles(ng.in_p15(local_tensor(tangent_capped(cap=1.25)), S),
                                                   DETAIL_HP=local_tensor(tangent_map(taps=((2.0, 0.2),), power=4.0)))
    return c


def set_d7():
    c = baselines({})
    for cap in (1.0, 1.25):
        for S in S_GRID: c[f"D7 cap{cap} S{S}"] = ng.in_p15(tangent_capped(cap=cap), S)
    for S in S_GRID: c[f"D r3p2 S{S}"] = combo(S, ((3.0, 0.33),), 2.0)
    return c


def tangent_multi(rho=1.0, taps=((2.0, 0.33),), power=1.0, normal=False):
    """D4: correction averaged along the edge tangent with taps [(distance, weight), ...] on both sides (centre keeps
    1 - 2*sum(weights)), blended by coherence^power; optional normal-only (B1n) base."""
    base_hp = ng.directional() if normal else (lambda y: cr.band_highpass(y, 0.2))
    def hp(y):
        nx, ny, coh = ng.structure(y, rho)
        b = base_hp(y)
        sm = (1 - 2 * sum(w for _, w in taps)) * b
        for dist, w in taps: sm = sm + w * (ng.sample(b, -dist * ny, dist * nx) + ng.sample(b, dist * ny, -dist * nx))
        c = coh ** power
        return c * sm + (1 - c) * b
    return hp


D4 = {"r2t25": dict(taps=((2.0, 0.25),)), "r2t40": dict(taps=((2.0, 0.40),)), "r3": dict(taps=((3.0, 0.33),)),
      "r12": dict(taps=((1.0, 0.2), (2.0, 0.2))), "r123": dict(taps=((1.0, 0.15), (2.0, 0.15), (3.0, 0.15))),
      "r2 n": dict(taps=((2.0, 0.33),), normal=True), "r2 rho2": dict(taps=((2.0, 0.33),), rho=2.0)}


def set_d4():
    c = baselines({})
    for tag, kw in D4.items():
        for S in S_GRID: c[f"D4 {tag} S{S}"] = ng.in_p15(tangent_multi(**kw), S)
    return c


D5 = {"r2 p2": dict(taps=((2.0, 0.33),), power=2.0), "r2 p1.5": dict(taps=((2.0, 0.33),), power=1.5),
      "r2 p3": dict(taps=((2.0, 0.33),), power=3.0), "r12 p2": dict(taps=((1.0, 0.2), (2.0, 0.2)), power=2.0),
      "r2t40 p2": dict(taps=((2.0, 0.40),), power=2.0)}


def set_d5():
    c = baselines({})
    for tag, kw in D5.items():
        for S in S_GRID: c[f"D5 {tag} S{S}"] = ng.in_p15(tangent_multi(**kw), S)
    return c


D6 = {"r4": dict(taps=((4.0, 0.33),)), "r5": dict(taps=((5.0, 0.33),)), "r3t25": dict(taps=((3.0, 0.25),)),
      "r3t40": dict(taps=((3.0, 0.40),)), "r34": dict(taps=((3.0, 0.2), (4.0, 0.2))), "r3 p2": dict(taps=((3.0, 0.33),), power=2.0),
      "r246": dict(taps=((2.0, 0.15), (4.0, 0.15), (6.0, 0.15)))}


def set_d6():
    c = baselines({})
    for tag, kw in D6.items():
        for S in S_GRID: c[f"D6 {tag} S{S}"] = ng.in_p15(tangent_multi(**kw), S)
    return c


def combo(S, taps=((3.0, 0.33),), power=1.0, sp=None, fast=False):
    """P17 combined candidate: tangent-smoothed band (D) in P16's band slot, optional structure-aware strength limiter."""
    f = ng.in_p15(tangent_multi(taps=taps, power=power), S, fast)
    return with_toggles(f, LIMIT_SP=(0.8, sp, True)) if sp else f


def set_val():
    """Selection on CGVQD val (unseen by all P17 fitting): the leading D variants alone and with SPg."""
    c = baselines({})
    for S in S_GRID:
        c[f"SPg1.0 S{S}"] = with_toggles(ng.p15(S), LIMIT_SP=(0.8, 1.0, True))
        c[f"D r3p2 S{S}"] = combo(S, ((3.0, 0.33),), 2.0)
        c[f"D r4 S{S}"] = combo(S, ((4.0, 0.33),))
        c[f"D r3p2 SPg S{S}"] = combo(S, ((3.0, 0.33),), 2.0, sp=1.0)
        c[f"D r4 SPg S{S}"] = combo(S, ((4.0, 0.33),), sp=1.0)
    return c


def tangent_map_capped(cap, **kw):
    """D11: D8 with the smoothed detail term capped at cap x |own detail term| (cannot concentrate energy onto a stroke)."""
    inner = tangent_map(**kw)
    def f(y, m):
        lim = cap * m.abs()
        return inner(y, m).clamp(-lim, lim)
    return f


def d11_variants():
    soft = dict(taps=((2.0, 0.2),), power=4.0)
    return {"P17f": (1.25, lambda: tangent_map(**soft)),
            "D11 cap1.0": (1.0, lambda: tangent_map(**soft)),
            "D11 dcap": (1.25, lambda: tangent_map_capped(1.0, **soft)),
            "D11 cap1.0 dcap": (1.0, lambda: tangent_map_capped(1.0, **soft))}


def set_d11():
    """D11 screening (HUD worst pixel, W16): tighter band cap and/or capped D8 detail term, local tensor."""
    c = baselines({})
    for name, (cap, dm) in d11_variants().items():
        for S in S_GRID:
            c[f"{name} S{S}"] = with_toggles(ng.in_p15(local_tensor(tangent_capped(cap=cap)), S), DETAIL_HP=local_tensor(dm()))
    return c


def set_ffinal():
    """Regression-suite comparison for P17f (pre-registered in research/P17_RESEARCH.md): P16 HQ vs P17f, USM and competitors."""
    from _p9_pareto import usm
    c = {"Input": lambda x: x}
    soft = lambda: tangent_map(taps=((2.0, 0.2),), power=4.0)
    for S in S_GRID:
        c[f"P16 HQ S{S}"] = ng.p15(S)
        c[f"P17f HQ S{S}"] = with_toggles(ng.in_p15(local_tensor(tangent_capped(cap=1.25)), S), DETAIL_HP=local_tensor(soft()))
    for a in (0.25, 0.5, 0.75, 1.0): c[f"USM1.0 a{a}"] = usm(1.0, a)
    c.update(ng_sets.set_comp())
    return c


def set_final():
    """Regression-suite comparison (pre-registered in research/P17_RESEARCH.md): P16 HQ vs frozen P17c, plus the
    two components alone, USM and the usual competitors."""
    from _p9_pareto import usm
    c = {"Input": lambda x: x}
    for S in S_GRID:
        c[f"P16 HQ S{S}"] = ng.p15(S)
        c[f"P17c HQ S{S}"] = combo(S, ((3.0, 0.33),), 2.0, sp=1.0)
        c[f"D r3p2 S{S}"] = combo(S, ((3.0, 0.33),), 2.0)
        c[f"SPg1.0 S{S}"] = with_toggles(ng.p15(S), LIMIT_SP=(0.8, 1.0, True))
    for a in (0.25, 0.5, 0.75, 1.0): c[f"USM1.0 a{a}"] = usm(1.0, a)
    c.update(ng_sets.set_comp())
    return c


def set_spg():
    c = baselines({})
    for p in (0.5, 1.0, 1.5):
        for S in S_GRID: c[f"SPg{p} S{S}"] = with_toggles(ng.p15(S), LIMIT_SP=(0.8, p, True))
    return c


def set_sp():
    c = baselines({})
    for p in (0.5, 0.75, 1.0):
        for S in S_GRID: c[f"SP{p} S{S}"] = with_toggles(ng.p15(S), LIMIT_SP=(0.8, p))
    return c


ng_sets.SETS.update({"sl": set_sl, "d1": set_d1, "d2": set_d2, "d3": set_d3, "sm": set_sm, "sp": set_sp, "spg": set_spg, "d4": set_d4, "d5": set_d5, "d6": set_d6, "val": set_val, "final": set_final, "d7": set_d7, "d8": set_d8, "d8b": set_d8b, "d9": set_d9, "d10": set_d10, "ffinal": set_ffinal, "d11": set_d11})


# --- S cycle (after the SRGD check; SRGD's 4 spent scenes are now development data) ---
def _soft_local(): return local_tensor(tangent_map(taps=((2.0, 0.2),), power=4.0))


def _p17f(S): return with_toggles(ng.in_p15(local_tensor(tangent_capped(cap=1.25)), S), DETAIL_HP=_soft_local())


def set_s1():
    """S1 diagnosis: which P17f component loses on SRGD (spatial 2x upscale): band part (D7) or detail part (D8)."""
    c = baselines({})
    for S in S_GRID:
        c[f"P17f S{S}"] = _p17f(S)
        c[f"D7 local S{S}"] = ng.in_p15(local_tensor(tangent_capped(cap=1.25)), S)
        c[f"D8 local S{S}"] = with_toggles(ng.p15(S), DETAIL_HP=_soft_local())
    return c


def soft_gated(m0, m1):
    """S2: D8 weight fades from 1 at regional softness m <= m0 to 0 at m >= m1 (very soft regions = genuine blur, where
    the pixel-scale term restores real detail and tangent smoothing removes it). Uses the same regional m as the band switch."""
    d8 = _soft_local()
    def wrap(fn):
        def f(x):
            m = cr.regional(x, 1)[0]
            wd = ((m1 - m) / (m1 - m0)).clamp(0, 1)
            old = cr.DETAIL_HP
            cr.DETAIL_HP = lambda y, d: d + wd * (d8(y, d) - d)
            try: return fn(x)
            finally: cr.DETAIL_HP = old
        return f
    return wrap


S2_GATES = ((1.0, 1.2), (1.1, 1.4), (0.9, 1.1), (1.2, 1.6), (1.3, 1.8))


def set_s2():
    """S2 screening: P17f with D8 gated by regional softness."""
    c = baselines({})
    for S in S_GRID:
        c[f"P17f S{S}"] = _p17f(S)
        for g in S2_GATES:
            c[f"P17f gate{g[0]}-{g[1]} S{S}"] = soft_gated(*g)(ng.in_p15(local_tensor(tangent_capped(cap=1.25)), S))
    return c


def _p17h(S): return soft_gated(1.2, 1.6)(ng.in_p15(local_tensor(tangent_capped(cap=1.25)), S))


def set_sh():
    """Held-out SRGD check (pre-registered in research/P17_RESEARCH.md): P16 vs P17h, P17f for information, USM."""
    from _p9_pareto import usm
    c = {"Input": lambda x: x}
    for S in S_GRID:
        c[f"P16 HQ S{S}"] = ng.p15(S)
        c[f"P17h HQ S{S}"] = _p17h(S)
        c[f"P17f HQ S{S}"] = _p17f(S)
    for a in (0.25, 0.5, 0.75, 1.0): c[f"USM1.0 a{a}"] = usm(1.0, a)
    return c


def tangent_capped_base(base, rho=1.0, taps=((3.0, 0.33),), power=2.0, cap=1.25):
    """X1: D7 (capped tangent smoothing) on an arbitrary band high-pass `base` (y -> correction) instead of P16's q kernel."""
    def hp(y):
        nx, ny, coh = ng.structure(y, rho)
        b = base(y)
        sm = (1 - 2 * sum(w for _, w in taps)) * b
        for dist, w in taps: sm = sm + w * (ng.sample(b, -dist * ny, dist * nx) + ng.sample(b, dist * ny, -dist * nx))
        c = coh ** power
        m = cap * b.abs()
        return (c * sm + (1 - c) * b).clamp(-m, m)
    return hp


def _p17h_ng1(S): return soft_gated(1.2, 1.6)(ng.in_p15(local_tensor(tangent_capped_base(ng_sets.ng1_hp())), S))


def set_x1():
    """X1 screening (dev/val only, after the SRGD hold-out): P17h with NG1's LPIPS-trained band kernel as the D7 base.
    Hypothesis: NG1 won at matched g_mid but lost at matched g_grad (extra near-Nyquist energy); D7's tangent smoothing
    removes near-Nyquist energy along edges, so the combination may keep NG1's gain at both matchings."""
    c = baselines({})
    for S in S_GRID:
        c[f"P17h S{S}"] = _p17h(S)
        c[f"P17h-NG1 S{S}"] = _p17h_ng1(S)
        c[f"NG1 S{S}"] = ng.in_p15(ng_sets.ng1_hp(), S)
    return c


def _p17h_k(S, k): return soft_gated(1.2, 1.6)(ng.in_p15(local_tensor(tangent_capped(cap=1.25)), S, scale=k))


X2_GAINS = (1.15, 1.3)


def set_x2():
    """X2 screening (W16, dev/val only): P17h with the tangent-smoothed band term at gain k > 1. The smoothing removes
    some mid-band energy, so P17h needs ~14% more Strength than P16 for the same scene g, which raises glyph-edge peaks;
    a band gain supplies that intensity from the band term instead of from every term."""
    c = baselines({})
    for S in S_GRID:
        c[f"P17h S{S}"] = _p17h(S)
        for k in X2_GAINS: c[f"P17h k{k} S{S}"] = _p17h_k(S, k)
    return c


ng_sets.SETS.update({"s1": set_s1, "s2": set_s2, "sh": set_sh, "x1": set_x1, "x2": set_x2})


def _p17h_nod7(S): return soft_gated(1.2, 1.6)(ng.p15(S))


def set_z1():
    """Z1 (dev/val screen, after the Arm NSS run): P17h without the directional band term D7, i.e. P16 plus the
    softness-faded tangent-smoothed detail term (D8) only. On NSS output D7 alone was +0.2..+1.5% vs P16 and D8 carried
    the gain; this asks whether D7 earns its cost (the band tangent pass) on the development sets."""
    c = baselines({})
    for S in S_GRID:
        c[f"P17h S{S}"] = _p17h(S)
        c[f"P17h-noD7 S{S}"] = _p17h_nod7(S)
    return c


ng_sets.SETS["z1"] = set_z1


def p16_band(S, band):
    """P16 HQ with its band-term parameters (K, noise gain, kernel q) replaced; q sets the 5-tap blur [q/2, q/2, 1-2q,
    q/2, q/2] of the band high-pass (larger q = wider blur = the boost reaches lower frequencies)."""
    def f(x):
        cr.BAND = band
        try: return cr.spatial(x, cr.Controls(strength=S), False)
        finally: cr.BAND = ng.SHIP_BAND
    return f


F1_Q = (0.12, 0.16, 0.26, 0.32)


def set_f1():
    """F1 (multiscale frequency selection, after the QRISP run): P16 with the band kernel's q swept around the shipping
    0.2. Selected on fresh temporal-upscaler output (QRISP DLSS, Arm NSS; development data since their runs) and checked on
    the other sets, so the choice is not fitted where it is judged."""
    c = baselines({})
    for S in S_GRID:
        for q in F1_Q: c[f"P16 q{q} S{S}"] = p16_band(S, (ng.SHIP_BAND[0], ng.SHIP_BAND[1], q))
    return c


ng_sets.SETS["f1"] = set_f1


def q_of_s(S, q0, q1, s0, s1):
    """F2: band kernel q as a function of Strength: q0 at S <= s0, q1 at S >= s1, linear between."""
    return q0 + (q1 - q0) * min(max((S - s0) / (s1 - s0), 0.0), 1.0)


F2 = {"F2a": (0.12, 0.26, 0.8, 2.0), "F2b": (0.14, 0.26, 0.8, 2.0), "F2c": (0.12, 0.30, 0.8, 2.4), "F2d": (0.16, 0.24, 0.8, 2.0)}


def set_f2():
    """F2 (intensity-dependent frequency selection): F1 showed a finer band wins at g ~1.15 and a coarser one at g ~1.25
    on fresh temporal-upscaler output, so the band kernel's q rises with Strength. Selected on QRISP + Arm NSS; checked on
    the other sets."""
    c = baselines({})
    for S in S_GRID:
        for n, prm in F2.items(): c[f"{n} S{S}"] = p16_band(S, (ng.SHIP_BAND[0], ng.SHIP_BAND[1], q_of_s(S, *prm)))
    return c


ng_sets.SETS["f2"] = set_f2


def d7_faded(S, m0, m1):
    """Y4/P17j: P16 + D7 (capped tangent band term, local tensor) faded out by regional softness m: full D7 at m <= m0,
    P16's own band term at m >= m1 (same m map as the band switch). No D8. From the leave-one-set-out selection test
    (_p17y_select.py): at g 1.25 the threshold chosen on any five sets (m 0.89-0.96) improved the sixth."""
    d7 = local_tensor(tangent_capped(cap=1.25))
    def f(x):
        m = cr.regional(x, 1)[0]
        w = ((m1 - m) / (m1 - m0)).clamp(0, 1)
        base = lambda y: cr.band_highpass(y, ng.SHIP_BAND[2])
        return ng.in_p15(lambda y: base(y) + w * (d7(y) - base(y)), S)(x)
    return f


J1 = {"P17j a": (0.8, 0.95), "P17j b": (0.85, 1.0), "P17j c": (0.9, 1.05)}


def set_j1():
    c = baselines({})
    for S in S_GRID:
        c[f"D7 local S{S}"] = ng.in_p15(local_tensor(tangent_capped(cap=1.25)), S)
        for n, (a, b) in J1.items(): c[f"{n} S{S}"] = d7_faded(S, a, b)
    return c


ng_sets.SETS["j1"] = set_j1


def shock_term(sigma=1.0, kappa=1.0, power=2.0, cap=None):
    """E1 (edge-profile restoration, shock filter; new method class): on coherent edges the band term is replaced by one
    explicit shock-filter step, delta = (3x3 max - y) where the second derivative along the gradient of the
    Gaussian(sigma)-smoothed luma is negative, (3x3 min - y) where it is positive (Alvarez-Mazorra). The step steepens the
    edge profile toward the local extremes and never leaves the 3x3 range, so it adds no halo of its own.
    Weight = coherence^power (local tensor); kappa scales the shock step; cap limits |step| to cap x |band| (None: no cap)."""
    import torch.nn.functional as F
    def hp(y):
        b = cr.band_highpass(y, ng.SHIP_BAND[2])
        t = ng.taps(y, 1)
        mx = torch.stack([t(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)]).amax(0)
        mn = torch.stack([t(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)]).amin(0)
        s = ng.gblur(y, sigma); u = ng.taps(s, 1)
        gx, gy = (u(1, 0) - u(-1, 0)) / 2, (u(0, 1) - u(0, -1)) / 2
        xx, yy = u(1, 0) - 2 * s + u(-1, 0), u(0, 1) - 2 * s + u(0, -1)
        xy = (u(1, 1) - u(-1, 1) - u(1, -1) + u(-1, -1)) / 4
        lnn = gx * gx * xx + 2 * gx * gy * xy + gy * gy * yy
        d = kappa * torch.where(lnn < 0, mx - y, mn - y)
        if cap is not None: m = cap * b.abs(); d = d.clamp(-m, m)
        w = structure_local(y)[2] ** power
        return b + w * (d - b)
    return hp


E1 = {"E1 k0.5": dict(kappa=0.5), "E1 k1": dict(kappa=1.0), "E1 k1 p1": dict(kappa=1.0, power=1.0),
      "E1 k1 cap1.25": dict(kappa=1.0, cap=1.25), "E1 k1 s2": dict(kappa=1.0, sigma=2.0)}


def set_e1():
    """E1 screening: shock-filter band term on coherent edges (inside P16: gate, support, Nyquist, limiter unchanged)."""
    c = baselines({})
    for S in S_GRID:
        for n, kw in E1.items(): c[f"{n} S{S}"] = ng.in_p15(shock_term(**kw), S)
    return c


ng_sets.SETS["e1"] = set_e1


def bilateral(x, tau, ss=1.0, r=2):
    """B1: 5x5 bilateral prefilter (spatial sigma ss, range sigma tau on perceptual luma; weights shared by RGB)."""
    y = ng.ylum(x); ty, tx = ng.taps(y, r), ng.taps(x[:, :3], r)
    acc, ws = torch.zeros_like(x[:, :3]), torch.zeros_like(y)
    for j in range(-r, r + 1):
        for i in range(-r, r + 1):
            w = math.exp(-(i * i + j * j) / (2 * ss * ss)) * torch.exp(-((ty(i, j) - y) / tau).square())
            acc += w * tx(i, j); ws += w
    return torch.cat((acc / ws, x[:, 3:]), 1)


def set_b1():
    """B1 (from the M1 control): edge-preserving single-frame prefilter, then P16 (denoise-then-sharpen)."""
    c = baselines({})
    for S in S_GRID:
        for tau in (0.01, 0.015, 0.02):
            c[f"B1 t{tau} S{S}"] = (lambda S, tau: lambda x: ng.p15(S)(bilateral(x, tau)))(S, tau)
    return c


ng_sets.SETS["b1"] = set_b1


def set_l1():
    """L1: learned non-linear band term (_p17l_learn.py) inside P16; model from env L1_MODEL (A or B). Evaluate each
    fold's model only on the sets it was not trained on."""
    import os
    from _p17l_learn import Net, hp_of
    net = Net().cuda(); net.load_state_dict(torch.load(f"research/claude_p17l_l1_{os.environ['L1_MODEL']}.pt")); net.eval()
    c = baselines({})
    for S in S_GRID: c[f"L1 S{S}"] = ng.in_p15(hp_of(net), S)
    return c


ng_sets.SETS["l1"] = set_l1


def set_gi():
    """Pre-registered GameIR check (P17_RESEARCH.md): the frozen finalists vs P16 (baselines() adds USM as reference)."""
    c = baselines({})
    for S in S_GRID:
        c[f"D7 local S{S}"] = ng.in_p15(local_tensor(tangent_capped(cap=1.25)), S)
        c[f"P17j a S{S}"] = d7_faded(S, *J1["P17j a"])
        c[f"SL r1.0 S{S}"] = with_toggles(ng.p15(S), LIMIT_R5=1.0)
    return c


ng_sets.SETS["gi"] = set_gi


def set_t1():
    """T1: P16 run in another transfer domain, x -> x^g, P16, ^(1/g) (RGB only; alpha kept)."""
    c = baselines({})
    for S in S_GRID:
        for g in (0.75, 1.5, 2.2):
            c[f"T1 g{g} S{S}"] = (lambda S, g: lambda x: torch.cat(
                (ng.p15(S)(torch.cat((x[:, :3].clamp_min(0) ** g, x[:, 3:]), 1))[:, :3].clamp_min(0) ** (1 / g), x[:, 3:]), 1))(S, g)
    return c


ng_sets.SETS["t1"] = set_t1


def blur_sigma(y, eps=1e-4):
    """AB1 local edge-blur estimate (Zhuo-Sim gradient ratio, re-blur sigma 1), |grad|^2-weighted 5x5 mean."""
    def grad(u):
        t = ng.taps(u, 1); return ((t(1, 0) - t(-1, 0)) / 2).square() + ((t(0, 1) - t(0, -1)) / 2).square()
    g1, g2 = grad(y), grad(ng.gblur(y, 1.0))
    r2 = (g1 / (g2 + eps)).clamp_min(1.0 + 1e-3)
    sb = (1 / (r2 - 1).sqrt()).clamp(0.3, 3.0)
    t1, t2 = ng.taps(g1 * sb, 2), ng.taps(g1, 2)
    num = sum(t1(i, j) for i in range(-2, 3) for j in range(-2, 3)); den = sum(t2(i, j) for i in range(-2, 3) for j in range(-2, 3))
    return num / (den + eps), den / 25


AB1_RAMP = None  # (s0, s1): 25th / 75th percentile of the estimate on dev edges, fixed by _p17ab_calib.py


def ab_term(sign, qlo=0.1, qhi=0.35):
    def hp(y):
        s, _ = blur_sigma(y); s0, s1 = AB1_RAMP
        u = ((s - s0) / (s1 - s0)).clamp(0, 1)
        if sign < 0: u = 1 - u
        return cr.band_highpass(y, qlo + (qhi - qlo) * u)
    return hp


def set_ab1():
    """AB1: per-pixel band scale q from the local blur estimate (+: blurrier -> coarser band; -: blurrier -> finer)."""
    import json
    global AB1_RAMP
    AB1_RAMP = tuple(json.load(open("research/claude_p17ab_calib.json"))["ramp"])
    c = baselines({})
    for S in S_GRID:
        c[f"AB1+ S{S}"] = ng.in_p15(ab_term(+1), S)
        c[f"AB1- S{S}"] = ng.in_p15(ab_term(-1), S)
    return c


ng_sets.SETS["ab1"] = set_ab1


def set_it1():
    """IT1: P16 cascaded k times at the same Strength (each pass re-estimates gate, regional strength and limiter)."""
    def casc(S, k):
        def f(x):
            for _ in range(k): x = ng.p15(S)(x)
            return x
        return f
    c = baselines({})
    for S in S_GRID:
        for k in (2, 3): c[f"IT{k} S{S}"] = casc(S, k)
    return c


ng_sets.SETS["it1"] = set_it1


def edge_weight(y, p, tau=0.004):
    """IT2e: coherence^p (coh = coherence^2 as structure_local) x energy gate e/(e+tau) from the 3x3 Sobel tensor."""
    import torch.nn.functional as F
    t = ng.taps(y, 1)
    gx = (t(1, -1) - t(-1, -1)) + 2 * (t(1, 0) - t(-1, 0)) + (t(1, 1) - t(-1, 1))
    gy = (t(-1, 1) - t(-1, -1)) + 2 * (t(0, 1) - t(0, -1)) + (t(1, 1) - t(1, -1))
    k = torch.tensor([0.25, 0.5, 0.25], device=y.device, dtype=y.dtype)
    def bl(z):
        z = F.conv2d(F.pad(z, (1, 1, 0, 0), mode="replicate"), k.view(1, 1, 1, -1))
        return F.conv2d(F.pad(z, (0, 0, 1, 1), mode="replicate"), k.view(1, 1, -1, 1))
    jxx, jyy, jxy = bl(gx * gx), bl(gy * gy), bl(gx * gy)
    e = jxx + jyy
    coh = ((((jxx - jyy).square() + 4 * jxy.square()).sqrt()) / (e + 1e-10)).square()
    return coh ** p * e / (e + tau)


def set_it2e():
    """IT2e: second P16 pass applied only on coherent edges (pre-registered in P17_RESEARCH.md)."""
    def f(S, p):
        def g(x):
            y1 = ng.p15(S)(x); y2 = ng.p15(S)(y1)
            w = edge_weight(ng.ylum(y1), p)
            return torch.cat((y1[:, :3] + w * (y2[:, :3] - y1[:, :3]), x[:, 3:]), 1)
        return g
    c = baselines({})
    for S in S_GRID:
        for p in (2, 1): c[f"IT2e p{p} S{S}"] = f(S, p)
    return c


ng_sets.SETS["it2e"] = set_it2e


def soft_gated_s(m0, m1, S, s0, s1):
    """P17s: soft_gated with D8's weight also ramped by Strength, r(S) = clamp((S - s0) / (s1 - s0), 0, 1)."""
    d8 = _soft_local(); r = min(1.0, max(0.0, (S - s0) / (s1 - s0)))
    def wrap(fn):
        def f(x):
            m = cr.regional(x, 1)[0]
            wd = r * ((m1 - m) / (m1 - m0)).clamp(0, 1)
            old = cr.DETAIL_HP
            cr.DETAIL_HP = lambda y, d: d + wd * (d8(y, d) - d)
            try: return fn(x)
            finally: cr.DETAIL_HP = old
        return f
    return wrap


PS = {"P17s a": (0.8, 1.6), "P17s b": (1.2, 2.0), "P17s c": (1.6, 2.4)}


def _p17s(S, s0, s1): return soft_gated_s(1.2, 1.6, S, s0, s1)(ng.in_p15(local_tensor(tangent_capped(cap=1.25)), S))


def set_ps():
    """Cycle PS (pre-registered): P17h and the three strength-ramped D8 variants."""
    c = baselines({})
    for S in S_GRID:
        c[f"P17h S{S}"] = _p17h(S)
        for n, (a, b) in PS.items(): c[f"{n} S{S}"] = _p17s(S, a, b)
    return c


ng_sets.SETS["ps"] = set_ps


def set_fr():
    """Fresh validation (cycle PS, pre-registered): P17h (promotable) and P17s c (information only)."""
    c = baselines({})
    for S in S_GRID:
        c[f"P17h S{S}"] = _p17h(S)
        c[f"P17s c S{S}"] = _p17s(S, *PS["P17s c"])
    return c


ng_sets.SETS["fr"] = set_fr


def _w5(q):
    """Shipping 5x5 band-kernel weights (as candidate_ref.band_highpass): {(i, j): w}, sum 1."""
    a, o = (1 - 2 * q) * (q / 2), (q / 2) * (q / 2)
    w = {}
    for j in range(-2, 3):
        for i in range(-2, 3):
            if i == 0 and j == 0: w[(i, j)] = (1 - 2 * q) ** 2
            elif i == 0 or j == 0: w[(i, j)] = a
            else: w[(i, j)] = o
    return w


def robust_band(psi, q=None):
    """LL: sum_q w_q psi(c - y_q) (local-Laplacian-style per-tap remap of P16's band high-pass)."""
    q = ng.SHIP_BAND[2] if q is None else q; w = _w5(q)
    def hp(y):
        t = cr.taps(y, 2); c = t(0, 0)
        return sum(wq * psi(c - t(i, j)) for (i, j), wq in w.items() if (i, j) != (0, 0))
    return hp


LL_PSI = {"LLt 0.03": lambda d: 0.03 * torch.tanh(d / 0.03), "LLt 0.06": lambda d: 0.06 * torch.tanh(d / 0.06),
          "LLt 0.12": lambda d: 0.12 * torch.tanh(d / 0.12), "LLb": lambda d: d * (1 + torch.exp(-d.square() / (2 * 0.03 ** 2)))}


def _ll_detail(psi):
    rb = robust_band(psi)
    def f(y, detail):
        lin = cr.band_highpass(y, ng.SHIP_BAND[2])
        return detail * (rb(y).abs() / (lin.abs() + 1e-6)).clamp(max=1.0)
    return f


def set_ll():
    """Cycle LL (pre-registered): robust band term variants inside P16."""
    c = baselines({})
    for S in S_GRID:
        for n, psi in LL_PSI.items(): c[f"{n} S{S}"] = ng.in_p15(robust_band(psi), S)
        c[f"LLt 0.06 +d S{S}"] = with_toggles(ng.in_p15(robust_band(LL_PSI["LLt 0.06"]), S), DETAIL_HP=_ll_detail(LL_PSI["LLt 0.06"]))
    return c


ng_sets.SETS["ll"] = set_ll


def chroma_term(lam, S, threshold2=None):
    """CH: lam*S x band high-pass of each colour difference C = RGB - Y, limited to C's 3x3 range (applied after P16).
    threshold2 (P19; None = P17/P18): squared grain threshold (number or callable(x) -> map, grain^2 + noise floor^2);
    the gain is then scaled by edge^2 / (edge^2 + threshold2), edge = max over channels of (|e - w| + |s - n|) / 4 of C."""
    import torch.nn.functional as F
    def f(x):
        y = ng.ylum(x); C = x[:, :3] - y
        hp = torch.cat([cr.band_highpass(C[:, k:k + 1], ng.SHIP_BAND[2]) for k in range(3)], 1)
        Cp = F.pad(C, (1, 1, 1, 1), mode="replicate"); hi, lo = F.max_pool2d(Cp, 3, 1), -F.max_pool2d(-Cp, 3, 1)
        k = lam * S
        if threshold2 is not None:
            n, s, w, e = Cp[..., :-2, 1:-1], Cp[..., 2:, 1:-1], Cp[..., 1:-1, :-2], Cp[..., 1:-1, 2:]
            edge = (0.25 * ((e - w).abs() + (s - n).abs())).amax(1, keepdim=True)
            t2 = threshold2(x) if callable(threshold2) else threshold2
            k = k * (edge.square() + 1e-12) / (edge.square() + t2 + 1e-12)
        Cn = (C + k * hp).clamp(lo, hi)
        return Cn - C
    return f


def set_ch():
    """Cycle CH (pre-registered): P16 + chroma detail term."""
    c = baselines({})
    for S in S_GRID:
        for lam in (0.1, 0.25, 0.5):
            c[f"CH {lam} S{S}"] = (lambda S, lam: lambda x: (lambda o: torch.cat(((o[:, :3] + chroma_term(lam, S)(x)).clamp(0, 1), o[:, 3:]), 1))(ng.p15(S)(x)))(S, lam)
    return c


ng_sets.SETS["ch"] = set_ch


def d7_shock(lam):
    """CB: D7 (local tensor, cap 1.25) plus lam x E1 cap 1.25's change to the band term."""
    d7 = local_tensor(tangent_capped(cap=1.25)); sh = shock_term(kappa=1.0, cap=1.25)
    def hp(y):
        out = d7(y)
        if lam: out = out + lam * (sh(y) - cr.band_highpass(y, ng.SHIP_BAND[2]))
        return out
    return hp


def _with_ch(fn, lam, S):
    return lambda x: (lambda o: torch.cat(((o[:, :3] + chroma_term(lam, S)(x)).clamp(0, 1), o[:, 3:]), 1))(fn(x))


CB = {"CB a": ((0.8, 1.6), 0.0), "CB b": ((0.8, 1.6), 0.5), "CB c": ((0.8, 1.6), 1.0), "CB d": ((1.6, 2.4), 1.0)}


def set_cb():
    """Cycle CB (pre-registered): D7 + capped shock step + ramped D8 + chroma term."""
    c = baselines({})
    for S in S_GRID:
        for n, ((s0, s1), lam) in CB.items():
            c[f"{n} S{S}"] = _with_ch(soft_gated_s(1.2, 1.6, S, s0, s1)(ng.in_p15(d7_shock(lam), S)), 0.5, S)
    return c


ng_sets.SETS["cb"] = set_cb


CB2 = {"CB e": ((0.8, 1.6), (1.0, 1.3)), "CB f": ((0.8, 1.6), (0.9, 1.2)), "CB g": ((1.2, 2.0), (1.2, 1.6)), "CB h": ((1.2, 2.0), (1.0, 1.3))}


def set_cb2():
    """Cycle CB2 (pre-registered): CB b with D8's softness fade / Strength ramp varied."""
    c = baselines({})
    for S in S_GRID:
        for n, ((s0, s1), (m0, m1)) in CB2.items():
            c[f"{n} S{S}"] = _with_ch(soft_gated_s(m0, m1, S, s0, s1)(ng.in_p15(d7_shock(0.5), S)), 0.5, S)
    return c


ng_sets.SETS["cb2"] = set_cb2


def _with_ch_gated(fn, lam, S, m0, m1):
    """CH weighted by regional softness: clamp((m - m0) / (m1 - m0), 0, 1)."""
    def f(x):
        o = fn(x); wch = ((cr.regional(x, 1)[0] - m0) / (m1 - m0)).clamp(0, 1)
        return torch.cat(((o[:, :3] + wch * chroma_term(lam, S)(x)).clamp(0, 1), o[:, 3:]), 1)
    return f


def _cb_g_core(S): return soft_gated_s(1.2, 1.6, S, 1.2, 2.0)(ng.in_p15(d7_shock(0.5), S))


def set_cb3():
    """Cycle CB3 (pre-registered): CB g with the chroma term gated by regional softness, and without it."""
    c = baselines({})
    for S in S_GRID:
        c[f"CB i S{S}"] = _with_ch_gated(_cb_g_core(S), 0.5, S, 0.9, 1.3)
        c[f"CB j S{S}"] = _with_ch_gated(_cb_g_core(S), 0.5, S, 1.0, 1.4)
        c[f"CB k S{S}"] = _cb_g_core(S)
    return c


ng_sets.SETS["cb3"] = set_cb3


def shock_term3(kappa=1.0, cap=1.25, power=2.0):
    """CB j3: E1's shock step with the sign from the 3x3 neighbourhood (Sobel gradient, Sobel-smoothed Hessian)."""
    def hp(y):
        b = cr.band_highpass(y, ng.SHIP_BAND[2]); t = ng.taps(y, 1)
        c, n, s, w, e = t(0, 0), t(0, -1), t(0, 1), t(-1, 0), t(1, 0)
        nw, ne, sw, se = t(-1, -1), t(1, -1), t(-1, 1), t(1, 1)
        mx = torch.stack([c, n, s, w, e, nw, ne, sw, se]).amax(0); mn = torch.stack([c, n, s, w, e, nw, ne, sw, se]).amin(0)
        gx = (ne - nw) + 2 * (e - w) + (se - sw); gy = (sw - nw) + 2 * (s - n) + (se - ne)
        xx = ((nw - 2 * n + ne) + 2 * (w - 2 * c + e) + (sw - 2 * s + se)) / 4
        yy = ((nw - 2 * w + sw) + 2 * (n - 2 * c + s) + (ne - 2 * e + se)) / 4
        xy = (nw - ne - sw + se) / 4
        lnn = gx * gx * xx + 2 * gx * gy * xy + gy * gy * yy
        d = kappa * torch.where(lnn < 0, mx - c, mn - c)
        m = cap * b.abs(); d = d.clamp(-m, m)
        wgt = structure_local(y)[2] ** power
        return b + wgt * (d - b)
    return hp


def d7_shock3(lam):
    d7 = local_tensor(tangent_capped(cap=1.25)); sh = shock_term3()
    return lambda y: d7(y) + lam * (sh(y) - cr.band_highpass(y, ng.SHIP_BAND[2]))


def set_cbj3():
    """CB j and its shader-feasible variant CB j3 (equivalence screen)."""
    c = baselines({})
    for S in S_GRID:
        c[f"CB j S{S}"] = _with_ch_gated(_cb_g_core(S), 0.5, S, 1.0, 1.4)
        c[f"CB j3 S{S}"] = _with_ch_gated(soft_gated_s(1.2, 1.6, S, 1.2, 2.0)(ng.in_p15(d7_shock3(0.5), S)), 0.5, S, 1.0, 1.4)
    return c


ng_sets.SETS["cbj3"] = set_cbj3


def shock_term5(kappa=1.0, cap=1.25, power=2.0):
    """CB j5: E1's shock step with the sign from binomial-3x3-blurred luma (5x5 support)."""
    import torch.nn.functional as F
    k = None
    def hp(y):
        nonlocal k
        b = cr.band_highpass(y, ng.SHIP_BAND[2]); t = ng.taps(y, 1)
        mx = torch.stack([t(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)]).amax(0)
        mn = torch.stack([t(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)]).amin(0)
        kk = torch.tensor([0.25, 0.5, 0.25], device=y.device, dtype=y.dtype)
        s = F.conv2d(F.pad(y, (1, 1, 0, 0), mode="replicate"), kk.view(1, 1, 1, -1))
        s = F.conv2d(F.pad(s, (0, 0, 1, 1), mode="replicate"), kk.view(1, 1, -1, 1))
        u = ng.taps(s, 1)
        gx, gy = (u(1, 0) - u(-1, 0)) / 2, (u(0, 1) - u(0, -1)) / 2
        xx, yy = u(1, 0) - 2 * s + u(-1, 0), u(0, 1) - 2 * s + u(0, -1)
        xy = (u(1, 1) - u(-1, 1) - u(1, -1) + u(-1, -1)) / 4
        lnn = gx * gx * xx + 2 * gx * gy * xy + gy * gy * yy
        d = kappa * torch.where(lnn < 0, mx - y, mn - y)
        m = cap * b.abs(); d = d.clamp(-m, m)
        return b + structure_local(y)[2] ** power * (d - b)
    return hp


def set_cbj5():
    """CB j5 (equivalence screen vs CB j, whose results are in claude_p17cbj3_*)."""
    c = baselines({})
    sh = shock_term5()
    d7 = local_tensor(tangent_capped(cap=1.25))
    hp = lambda y: d7(y) + 0.5 * (sh(y) - cr.band_highpass(y, ng.SHIP_BAND[2]))
    for S in S_GRID:
        c[f"CB j5 S{S}"] = _with_ch_gated(soft_gated_s(1.2, 1.6, S, 1.2, 2.0)(ng.in_p15(hp, S)), 0.5, S, 1.0, 1.4)
    return c


ng_sets.SETS["cbj5"] = set_cbj5


def set_cbv():
    """Fresh validation on qrisp_train2 (pre-registered): CB j (promotable, frozen) and CB j5 (shader-feasible stand-in)."""
    c = set_cbj3(); c = {k: v for k, v in c.items() if not k.startswith("CB j3")}
    for k, v in set_cbj5().items():
        if k.startswith("CB j5"): c[k] = v
    return c


ng_sets.SETS["cbv"] = set_cbv
