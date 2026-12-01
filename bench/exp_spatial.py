"""Experiment harness (Claude, after Codex handoff): variants of the HQ/Fast candidate model in torch,
scored with Codex's validation composite (select_settings.summary_score) and edge probes."""
import numpy as np
import torch
from benchmark_spatial import datasets, evaluate, family_means
from candidate_ref import Controls, FITS, effective, perceptual_luma, apply
from methods import taps
from restoration_metrics import ImageMetrics
from restoration_probes import steps, measure_edge
from select_settings import summary_score
from spatial_models import EPS
from common import DEV, q8

TRIPLETS_SPARSE = [((-1, -1), (0, -1), (1, -1)), ((-1, 0), (0, 0), (1, 0)), ((-1, 1), (0, 1), (1, 1)),
                   ((-1, -1), (-1, 0), (-1, 1)), ((0, -1), (0, 0), (0, 1)), ((1, -1), (1, 0), (1, 1)),
                   ((-2, 0), (-1, 0), (0, 0)), ((0, 0), (1, 0), (2, 0)), ((0, -2), (0, -1), (0, 0)), ((0, 0), (0, 1), (0, 2))]
TRIPLETS_WIDE = TRIPLETS_SPARSE + [((-2, -1), (-1, -1), (0, -1)), ((0, -1), (1, -1), (2, -1)), ((-2, 1), (-1, 1), (0, 1)),
                                   ((0, 1), (1, 1), (2, 1)), ((-1, -2), (-1, -1), (-1, 0)), ((-1, 0), (-1, 1), (-1, 2)),
                                   ((1, -2), (1, -1), (1, 0)), ((1, 0), (1, 1), (1, 2))]


def overlap_ratio(y, triplets, eps_scale):
    t = taps(y, 2)
    ov = tot = 0
    for l, m, r in triplets:
        a = t(*m) - t(*l); b = t(*r) - t(*m)
        ov = ov + ((a + b).abs() - (a - b).abs()).clamp_min(0)
        tot = tot + a.abs() + b.abs()
    return ov / (tot + eps_scale * EPS), ov


def analyze_v(rgb, controls=Controls(), fast=False, opts=None):
    """opts keys: peak_gate (tau or None), evid ('luma'|'green'|'wide'|'sparse'), fit (override tuple)."""
    o = opts or {}
    y = perceptual_luma(rgb, 1)
    t = taps(y, 2)
    c = t(0, 0)
    n, s, w, e = t(0, -1), t(0, 1), t(-1, 0), t(1, 0)
    nw, ne, sw, se = t(-1, -1), t(1, -1), t(-1, 1), t(1, 1)
    nn, ss, ww, ee = t(0, -2), t(0, 2), t(-2, 0), t(2, 0)
    k1, k2, k3, freq, base, ratio_min, transition, margin, peaks, grain = o.get('fit', FITS[fast])
    ey = rgb[:, 1:2] if o.get('evid_channel') == 'green' else y
    trip = TRIPLETS_SPARSE if (fast or o.get('evid') == 'sparse') else TRIPLETS_WIDE
    if o.get('evid') == '3x3':
        trip = TRIPLETS_SPARSE[:6]
    ratio, ov = overlap_ratio(ey, trip, 1 if trip is not TRIPLETS_WIDE else 9)
    if o.get('evid') == 'none':
        ratio = torch.full_like(ratio, o.get('fixed_ratio', 0.5))
    if fast:
        ov = 0.5 * ov / len(trip)
    row = torch.cat([c, n, s, w, e, nw, ne, sw, se], 1)
    lo, hi = row.amin(1, keepdim=True), row.amax(1, keepdim=True)
    span = hi - lo
    strength, stability, grain_adjust, margin_adjust = effective(controls)
    confidence = ((ratio - ratio_min) / transition).clamp(0, 1)
    near = 0.25 * (((c - w) + (c - e)) + ((c - n) + (c - s)))
    diag = 0.25 * (((c - nw) + (c - ne)) + ((c - sw) + (c - se)))
    far = 0.25 * (((c - ww) + (c - ee)) + ((c - nn) + (c - ss)))
    nyquist = (near.abs() / ((EPS + span) * freq)).clamp(0, 1)
    gain = strength * (1 - stability * nyquist) * (base + (1 - base) * confidence)
    support = 1.0
    if fast:
        sig = 0.05 * (2 * ov * len(trip)) if False else 0.05 * o.get('_ovsum', 0) if False else None
    amount = gain * (k1 * near + k2 * diag + k3 * far)
    pk = peaks * confidence * far.abs()
    tau = o.get('peak_gate')
    tau2 = o.get('peak_two_sided')
    if tau2 is not None:
        # True peaks/valleys rise above (or dip below) BOTH neighbours along some axis or diagonal; edge shoulders never do.
        up = torch.maximum(torch.maximum(c - torch.maximum(w, e), c - torch.maximum(n, s)),
                           torch.maximum(c - torch.maximum(nw, se), c - torch.maximum(ne, sw)))
        dn = torch.maximum(torch.maximum(torch.minimum(w, e) - c, torch.minimum(n, s) - c),
                           torch.maximum(torch.minimum(nw, se) - c, torch.minimum(ne, sw) - c))
        g_up = (up / (tau2 * span + EPS)).clamp(0, 1)
        g_dn = (dn / (tau2 * span + EPS)).clamp(0, 1)
    elif tau is not None:
        g_up = (1 - (hi - c) / (tau * span + EPS)).clamp(0, 1)
        g_dn = (1 - (c - lo) / (tau * span + EPS)).clamp(0, 1)
    else:
        g_up = g_dn = 1.0
    base_extra = (margin + margin_adjust) * span
    upper = (hi - c) + base_extra + pk * g_up + EPS
    lower = (c - lo) + base_extra + pk * g_dn + EPS
    normalized = (amount / torch.where(amount >= 0, upper, lower)).square()
    delta = amount * torch.rsqrt((1 + normalized.square()).sqrt())
    return c, delta, confidence


def model_fn(controls=Controls(), opts=None):
    def fn(x):
        c, d, conf = analyze_v(x[:, :3], controls, False, opts)
        out = apply(x[:, :3], c, d, conf, 1, 0)
        return torch.cat((out, x[:, 3:]), 1)
    return fn


_cache = {}


def setup(split='val', count=20):
    key = (split, count)
    if key not in _cache:
        ids, truth, inputs = datasets(split, count)
        metrics = ImageMetrics(DEV, dists=False)
        ref = evaluate(lambda x: x, truth.to(DEV), inputs, metrics)
        _cache[key] = (truth.to(DEV), inputs, metrics, ref)
    return _cache[key]


def edge_stats(fn):
    designs, lines, src = steps()
    with torch.no_grad():
        out = q8(fn(src))
    y = (out[:, :3] * torch.tensor([0.2126, 0.7152, 0.0722], device=out.device).view(1, 3, 1, 1)).sum(1)
    r = [measure_edge(yy, d, des) for yy, d, des in zip(y, lines, designs)]
    return {k: float(np.max([q[k] for q in r]) if k in ('overshoot_pct', 'undershoot_pct') else np.mean([q[k] for q in r]))
            for k in ('width_px', 'overshoot_pct', 'undershoot_pct', 'ring_rms_pct', 'halo_width_px', 'edge_rmse_pct')}


def score(fn, split='val', count=20):
    truth, inputs, metrics, ref = setup(split, count)
    with torch.no_grad():
        res = evaluate(fn, truth, inputs, metrics)
    fam = {k: float(v.mean()) for k, v in family_means(res, 'lpips').items()}
    return {'composite': float(summary_score(res, ref)), **{f'lp_{k}': v for k, v in fam.items()}, **edge_stats(fn)}


def fmt(name, r):
    return (f"{name:28s} comp {r['composite']:.4f} | sharp {r['lp_sharp']:.4f} blur {r['lp_blur']:.4f} up {r['lp_upscale']:.4f} "
            f"noise {r['lp_noise']:.4f} alias {r['lp_alias']:.4f} | width {r['width_px']:.2f} over {r['overshoot_pct']:.2f} "
            f"under {r['undershoot_pct']:.2f} ring {r['ring_rms_pct']:.2f} halo {r['halo_width_px']:.2f}")
