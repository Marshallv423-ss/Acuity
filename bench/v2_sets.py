"""Framework v2 candidate sets (research/P17_RESEARCH.md, "Goal reset 2026-12-03 (evening)"). Registers into ng_sets.SETS."""
import torch
import ng_sets
import ng_proto as ng
import candidate_ref as cr
from candidate_ref import Controls, spatial

S_GRID = (0.2, 0.4, 0.8, 1.2, 1.6, 2.4, 3.2)
TQ_GRID = (0.4, 0.8, 1.6, 2.4, 3.2, 4.8, 6.4)  # smoothing lowers the gain; research grid may exceed the UI maximum of 4


def p16_stab(S, stab):
    """P16 with a different Stability (Nyquist protection) value; the mirror default is 0.73."""
    def f(x):
        cr.BAND = ng.SHIP_BAND
        return spatial(x, Controls(strength=S, stability=stab))
    return f


def set_ts():
    """TS probe: does P16's own Nyquist protection trade single-frame quality for temporal stability?"""
    c = {f"P15 HQ S{S}": ng.p15(S) for S in S_GRID}
    for st in (0.85, 1.0):
        for S in S_GRID: c[f"TS{st} S{S}"] = p16_stab(S, st)
    return c


ng_sets.SETS["ts"] = set_ts


def tq(S, sigma):
    """TQ (temporal quietness): P16 with both high-pass terms (pixel-scale detail and band) Gaussian-smoothed by sigma before
    gating and limiting, moving the gain from 0.35-0.5 c/px (where TAAU temporal error dominates) toward 0.1-0.3 c/px."""
    def f(x):
        cr.BAND = ng.SHIP_BAND
        cr.DETAIL_HP = lambda y, d: ng.gblur(d, sigma)
        cr.BAND_HP = lambda y: ng.gblur(cr.band_highpass(y, ng.SHIP_BAND[2]), sigma)
        try: return spatial(x, Controls(strength=S))
        finally: cr.DETAIL_HP = None; cr.BAND_HP = None
    return f


def set_tq():
    c = {f"P15 HQ S{S}": ng.p15(S) for S in S_GRID}
    for sg in (0.5, 0.7, 0.9):
        for S in TQ_GRID: c[f"TQ{sg} S{S}"] = tq(S, sg)
    return c


ng_sets.SETS["tq"] = set_tq


ATQ_GRID = (0.2, 0.4, 0.8, 1.2, 1.6, 2.4, 3.2, 4.8)


def _span(y):
    t = ng.taps(y, 1)
    nb = torch.stack([t(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)])
    return nb.amax(0) - nb.amin(0)


def atq(S, a, b, mode):
    """ATQ: high-pass terms smoothed (mode 'smooth', G 0.9) or halved (mode 'scale') where 3x3 span is high."""
    def mod(y, hp):
        w = ((_span(y) - a) / (b - a)).clamp(0, 1)
        return hp + w * (ng.gblur(hp, 0.9) - hp) if mode == "smooth" else hp * (1 - 0.5 * w)
    def f(x):
        cr.BAND = ng.SHIP_BAND
        cr.DETAIL_HP = lambda y, d: mod(y, d)
        cr.BAND_HP = lambda y: mod(y, cr.band_highpass(y, ng.SHIP_BAND[2]))
        try: return spatial(x, Controls(strength=S))
        finally: cr.DETAIL_HP = None; cr.BAND_HP = None
    return f


ATQ = {"ATQ a": (0.06, 0.15, "smooth"), "ATQ b": (0.04, 0.10, "smooth"), "ATQ c": (0.06, 0.15, "scale")}


def set_atq():
    c = {f"P15 HQ S{S}": ng.p15(S) for S in S_GRID}
    for n, (a, b, mode) in ATQ.items():
        for S in ATQ_GRID: c[f"{n} S{S}"] = atq(S, a, b, mode)
    return c


ng_sets.SETS["atq"] = set_atq


def set_cmp():
    """Competitor benchmark (owner request 2026-12-03): P16 vs ReShade CAS, LumaSharpen, AdaptiveSharpen (pinned upstream
    shaders run natively on D3D11 via native_baselines) at matched intensity. CB j / ATQ rows come from their own runs."""
    from _p9_pareto import native
    c = {f"P15 HQ S{S}": ng.p15(S) for S in S_GRID}
    # P17 (production Acuity.fx, 622da3e9...) run natively through gpurun, as the competitors are; S 4.0 is the UI maximum.
    for S in (*S_GRID, 4.0): c[f"P17 HQ S{S}"] = native("Acuity HQ", (S, 0.73, 0.0, 0.0))
    for s in (0.1, 0.25, 0.5, 0.75, 1.0): c[f"ReShade CAS S{s}"] = native("ReShade CAS", (0.0, s))
    for s in (0.2, 0.35, 0.65, 1.0, 1.5, 2.5): c[f"LumaSharpen S{s}"] = native("LumaSharpen", (s, 0.035, 1, 1.0))
    for s in (0.25, 0.45, 0.6, 0.8, 1.0, 1.5, 2.0): c[f"AdaptiveSharpen S{s}"] = native("AdaptiveSharpen", (s,))
    return c


ng_sets.SETS["cmp"] = set_cmp


def cbq(S, a, b):
    """CBQ: CB j (P17 cycle CB3, frozen) with ATQ's contrast-adaptive smoothing (G 0.9 where 3x3 span ramps a -> b)
    applied to both high-pass terms after CB j's own modifications (D7 + shock band term; D8 soft-gated, Strength-ramped
    pixel-scale term), then CB j's softness-gated chroma term."""
    import p17_sets as p
    def mod(y, hp):
        w = ((_span(y) - a) / (b - a)).clamp(0, 1)
        return hp + w * (ng.gblur(hp, 0.9) - hp)
    d8 = p._soft_local(); r = min(1.0, max(0.0, (S - 1.2) / (2.0 - 1.2))); band = p.d7_shock(0.5)
    def core(x):
        m = cr.regional(x, 1)[0]
        wd = r * ((1.6 - m) / (1.6 - 1.2)).clamp(0, 1)
        cr.BAND = ng.SHIP_BAND
        cr.DETAIL_HP = lambda y, d: mod(y, d + wd * (d8(y, d) - d))
        cr.BAND_HP = lambda y: mod(y, band(y))
        try: return spatial(x, Controls(strength=S))
        finally: cr.DETAIL_HP = None; cr.BAND_HP = None
    return p._with_ch_gated(core, 0.5, S, 1.0, 1.4)


def set_cbq():
    import p17_sets as p
    c = {f"P15 HQ S{S}": ng.p15(S) for S in S_GRID}
    for S in S_GRID: c[f"CB j S{S}"] = p._with_ch_gated(p._cb_g_core(S), 0.5, S, 1.0, 1.4)
    for n, (a, b) in {"CBQ a": (0.06, 0.15), "CBQ b": (0.04, 0.10)}.items():
        for S in ATQ_GRID: c[f"{n} S{S}"] = cbq(S, a, b)
    return c


ng_sets.SETS["cbq"] = set_cbq
