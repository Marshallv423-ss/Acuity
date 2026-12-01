"""Experimental one-pass restoration families with shader-sized support."""
from dataclasses import dataclass

import torch

from methods import taps
from shader_ref import luma

EPS = 1e-4


@dataclass(frozen=True)
class Model:
    radius: int = 2
    estimator: str = "scale"
    peaks: bool = True
    shrink: bool = False
    gamut: bool = False
    directional: bool = False
    bands: bool = False
    agree: bool = False
    signal: bool = True


MODELS = {
    "fixed13": Model(estimator="fixed", peaks=False),
    "scale13": Model(peaks=False),
    "peaks13": Model(),
    "shrink13": Model(shrink=True),
    "direction13": Model(directional=True),
    "gamut13": Model(gamut=True),
    "scale9": Model(radius=1),
    "overlap13": Model(estimator="overlap"),
    "overlap9": Model(radius=1, estimator="overlap"),
    "overlap25": Model(radius=2, estimator="overlap-wide"),
    "bands13": Model(estimator="overlap", bands=True),
    "bands25": Model(estimator="overlap-wide", bands=True),
    "agree25": Model(estimator="overlap-wide", agree=True),
    "lean25": Model(estimator="overlap-wide", signal=False),
}

PARAMETERS = {
    # bounded training range and initial value
    "cross": (0.1, 8.0, 3.4),
    "diag": (0.0, 5.0, 1.08),
    "outer": (-2.5, 2.5, -0.31),
    "nyquist": (0.0, 1.0, 0.9),
    "frequency": (0.07, 0.8, 0.22),
    "base": (0.02, 1.0, 0.43),
    "ratio": (0.15, 1.1, 0.36),
    "transition": (0.05, 0.9, 0.42),
    "overshoot": (0.001, 0.16, 0.015),
    "peak": (0.0, 2.5, 0.65),
    "noise": (0.0, 0.07, 0.009),
    "shrink": (0.0, 1.3, 0.4),
    "band": (-0.8, 0.8, -0.2),
    "broad": (-2.5, 3.0, 0.35),
}


def features(x, radius, estimator="scale"):
    return luma_features(luma(x), radius, estimator)


def luma_features(y, radius, estimator="scale"):
    t = taps(y, radius)
    c, e, w, s, n = t(0, 0), t(1, 0), t(-1, 0), t(0, 1), t(0, -1)
    se, sw, ne, nw = t(1, 1), t(-1, 1), t(1, -1), t(-1, -1)
    row = torch.cat([c, e, w, s, n, se, sw, ne, nw], dim=1)
    lo, hi = row.amin(1, keepdim=True), row.amax(1, keepdim=True)
    x1, y1 = 0.5 * ((c - e) + (c - w)), 0.5 * ((c - n) + (c - s))
    d1 = 0.25 * (((c - nw) + (c - ne)) + ((c - sw) + (c - se)))
    g1x, g1y = 0.5 * (e - w).abs(), 0.5 * (s - n).abs()
    energy = x1.abs() + y1.abs() + 0.4 * (g1x + g1y)
    if radius == 2:
        e2, w2, s2, n2 = t(2, 0), t(-2, 0), t(0, 2), t(0, -2)
        x2 = 0.125 * ((c - e2) + (c - w2))
        y2 = 0.125 * ((c - n2) + (c - s2))
        g2x, g2y = 0.25 * (e2 - w2).abs(), 0.25 * (s2 - n2).abs()
        evidence = x2.abs() + y2.abs() + 0.4 * (g2x + g2y)
        rx = (x2.abs() + 0.4 * g2x) / (x1.abs() + 0.4 * g1x + EPS)
        ry = (y2.abs() + 0.4 * g2y) / (y1.abs() + 0.4 * g1y + EPS)
        curv = 2 * (x2 + y2)
    else:
        # Smoothed first derivatives plus signed, scale-normalized diagonal curvature.
        gx = (ne - nw) + 2 * (e - w) + (se - sw)
        gy = (sw - nw) + 2 * (s - n) + (se - ne)
        evidence = 0.5 * d1.abs() + 0.05 * (gx.abs() + gy.abs())
        rx = ry = torch.zeros_like(c)
        curv = 0.5 * d1
    ratio = evidence / (energy + EPS)
    if estimator.startswith("overlap"):
        pairs = [(nw, n, ne), (w, c, e), (sw, s, se), (nw, w, sw), (n, c, s), (ne, e, se)]
        if radius == 2:
            pairs += [(w2, w, c), (c, e, e2), (n2, n, c), (c, s, s2)]
        if estimator == "overlap-wide":
            pairs += [(t(-2, -1), nw, n), (n, ne, t(2, -1)), (t(-2, 1), sw, s), (s, se, t(2, 1)),
                      (t(-1, -2), nw, w), (w, sw, t(-1, 2)), (t(1, -2), ne, e), (e, se, t(1, 2))]
        a, b = zip(*[(m - l, r - m) for l, m, r in pairs])
        overlap = sum(((v + u).abs() - (v - u).abs()).clamp_min(0) for v, u in zip(a, b))
        total = sum(v.abs() + u.abs() for v, u in zip(a, b))
        if estimator == "overlap-wide":
            ratio = overlap / (total + 9 * EPS)
            evidence = overlap / 9
        else:
            ratio = overlap / (total + EPS)
            evidence = 0.5 * overlap / len(a)
    return c, lo, hi, x1, y1, d1, rx, ry, curv, evidence, ratio


def apply_color(x, c, delta, gamut):
    if not gamut:
        return (x + delta).clamp(0, 1)
    target = (c + delta).clamp(0, 1)
    a = c - x.amin(1, keepdim=True)
    b = x.amax(1, keepdim=True) - c
    scale = torch.minimum(target / a.clamp_min(1e-6), (1 - target) / b.clamp_min(1e-6)).clamp(max=1)
    return (target + scale * (x - c)).clamp(0, 1)


def evaluate(x, f, p, model, diagnostics=False):
    c, lo, hi, dx, dy, diag, rx, ry, outer, coarse, ratio = f
    near = 0.5 * (dx + dy)
    span = hi - lo
    nyquist = (near.abs() / ((span + EPS) * p["frequency"])).clamp(0, 1)
    gain = 1 - p["nyquist"] * nyquist
    confidence = ((ratio - p["ratio"]) / p["transition"]).clamp(0, 1)
    support = coarse.square() / (coarse.square() + p["noise"] ** 2 + 1e-8) if model.signal else 1.0
    if model.estimator != "fixed":
        gain = gain * (p["base"] + (1 - p["base"]) * confidence) * support
    axial = near
    if model.directional:
        cx = ((rx - p["ratio"]) / p["transition"]).clamp(0, 1)
        cy = ((ry - p["ratio"]) / p["transition"]).clamp(0, 1)
        axial = 0.5 * ((0.5 + 0.5 * cx) * dx + (0.5 + 0.5 * cy) * dy)
    detail = p["cross"] * axial + p["diag"] * diag
    if model.radius == 2:
        detail = detail + p["outer"] * outer
    if model.bands:
        detail += p["band"] * (1 - confidence) * (2 * near - diag)
        detail += p["broad"] * confidence.square() * outer
    amount = gain * detail
    if model.shrink:
        amount = amount - p["shrink"] * (1 - support) * (1 - confidence) * near
    extra = p["overshoot"] * span
    if model.peaks:
        texture = torch.relu(outer * amount.sign()) if model.agree else outer.abs()
        extra = extra + p["peak"] * confidence * support * texture
    allow_up = (hi - c) + extra + EPS
    allow_down = (c - lo) + extra + EPS
    r2 = (amount / torch.where(amount >= 0, allow_up, allow_down)).square()
    delta = amount * torch.rsqrt(torch.sqrt(1 + r2.square()))
    y = apply_color(x, c, delta, model.gamut)
    if diagnostics:
        return y, delta, confidence, allow_up, allow_down
    return y


def restore(x, p, model, diagnostics=False):
    return evaluate(x, features(x, model.radius, model.estimator), p, model, diagnostics)
