"""Phase 3 end-to-end screen (Claude): shipping HQ with its strength scaled per frame by the TV-weighted
slope-overlap ratio R1 (frame mean of the local blur cue). s = strength * clip(1 + k (R1 - r0), lo, hi)."""
import sys
import torch
import torch.nn.functional as F
from candidate_ref import Controls, spatial
from exp_spatial import score, fmt


def frame_r1(x):
    g = x[:, 1:2]
    p = F.pad(g, (1,) * 4, mode="replicate")
    H, W = g.shape[-2:]
    ov = tv = 0
    for dx, dy in ((1, 0), (0, 1)):
        l = p[..., 1 - dy:1 - dy + H, 1 - dx:1 - dx + W]
        r = p[..., 1 + dy:1 + dy + H, 1 + dx:1 + dx + W]
        a, b = g - l, r - g
        ov = ov + torch.where(a * b > 0, 2 * torch.minimum(a.abs(), b.abs()), torch.zeros_like(a))
        tv = tv + a.abs() + b.abs()
    return (ov.sum((1, 2, 3)) / tv.sum((1, 2, 3)).clamp_min(1e-6))


def make(k, r0, lo=0.5, hi=2.5, base=0.8):
    def fn(x):
        r1 = frame_r1(x)
        out = []
        for i in range(x.shape[0]):
            m = min(max(1 + k * (r1[i].item() - r0), lo), hi)
            out.append(spatial(x[i:i + 1], Controls(strength=base * m), False))
        return torch.cat(out)
    return fn


if __name__ == "__main__":
    split = sys.argv[1] if len(sys.argv) > 1 else "train"
    print(fmt("HQ", score(make(0, 0.45), split)))
    for r0 in (0.40, 0.45):
        for k in (2, 4, 6):
            print(fmt(f"k{k} r0 {r0}", score(make(k, r0), split)))


# ---- per-pixel strength map variant (regional estimate) --------------------------------------------------
import candidate_ref as cr
from methods import taps
from spatial_models import EPS, luma_features


def overlap_maps(x):
    g = x[:, 1:2]
    p = F.pad(g, (1,) * 4, mode="replicate")
    H, W = g.shape[-2:]
    ov = tv = 0
    for dx, dy in ((1, 0), (0, 1)):
        l = p[..., 1 - dy:1 - dy + H, 1 - dx:1 - dx + W]
        r = p[..., 1 + dy:1 + dy + H, 1 + dx:1 + dx + W]
        a, b = g - l, r - g
        ov = ov + torch.where(a * b > 0, 2 * torch.minimum(a.abs(), b.abs()), torch.zeros_like(a))
        tv = tv + a.abs() + b.abs()
    return ov, tv


def regional_r1(x, sigma):
    """Ratio of Gaussian-weighted overlap and TV sums; sigma=None gives the frame value everywhere."""
    ov, tv = overlap_maps(x)
    if sigma is None:
        return (ov.sum((2, 3), keepdim=True) / tv.sum((2, 3), keepdim=True).clamp_min(1e-6)).expand_as(ov)
    from common import gauss_blur
    return gauss_blur(ov, sigma) / gauss_blur(tv, sigma).clamp_min(1e-6)


def hq_strength_map(rgb, s):
    """candidate_ref.analyze for HQ default controls (preset 0), with a per-pixel strength tensor s."""
    y = rgb[:, :3] @ torch.zeros(0) if False else cr.perceptual_luma(rgb[:, :3], 1)
    c, lo, hi, dx, dy, diag, _, _, far, coarse, ratio = luma_features(y, 2, "overlap-wide")
    ratio = cr.hq_overlap_ratio(cr.sanitize(rgb[:, :3], 1)[:, 1:2].clamp(0, 1))
    span = hi - lo
    k1, k2, k3, freq, base, ratio_min, transition, margin, peaks, grain = cr.FITS[False]
    stability = cr.Controls().stability
    confidence = ((ratio - ratio_min) / transition).clamp(0, 1)
    near = 0.5 * (dx + dy)
    nyquist = (near.abs() / ((EPS + span) * freq)).clamp(0, 1)
    gain = s * (1 - stability * nyquist) * (base + (1 - base) * confidence)
    t = taps(y, 1)
    n, so, w, e = t(0, -1), t(0, 1), t(-1, 0), t(1, 0)
    amount = gain * (k1 * near + k2 * diag + k3 * far)
    extra = margin * span
    ne, nw, se, sw = t(1, -1), t(-1, -1), t(1, 1), t(-1, 1)
    peak_up = torch.maximum(torch.maximum(c - torch.maximum(w, e), c - torch.maximum(n, so)),
                            torch.maximum(c - torch.maximum(nw, se), c - torch.maximum(ne, sw)))
    peak_dn = torch.maximum(torch.maximum(torch.minimum(w, e) - c, torch.minimum(n, so) - c),
                            torch.maximum(torch.minimum(nw, se) - c, torch.minimum(ne, sw) - c))
    scale = 1.0 / (cr.PEAK_GATE * span + EPS)
    allowance = peaks * confidence * far.abs()
    upper = (hi - c) + extra + allowance * (peak_up * scale).clamp(0, 1) + EPS
    lower = (c - lo) + extra + allowance * (peak_dn * scale).clamp(0, 1) + EPS
    normalized = (amount / torch.where(amount >= 0, upper, lower)).square()
    delta = amount * torch.rsqrt((1 + normalized.square()).sqrt())
    out = cr.apply(rgb[:, :3], c, delta, confidence, 1, 0)
    return torch.cat((out, rgb[:, 3:]), 1)


def make_map(k, r0, lo, hi, sigma, base=0.8):
    def fn(x):
        m = (1 + k * (regional_r1(x, sigma) - r0)).clamp(lo, hi)
        return hq_strength_map(x, base * m)
    return fn


def grid_r1(x, block=8, width=16, sparse=True):
    """Shader model: per 8x8 block sum overlap/TV over 4 sparse pixels (or all), 2x2-box mips down to a grid
    about `width` texels wide, bilinear sample (clamp) at pixel centres."""
    ov, tv = overlap_maps(x)
    if sparse == "rook":
        # One pixel per row and per column of each 8x8 block (columns 0,5,2,7,4,1,6,3): no lattice periodicity.
        H, W = ov.shape[-2:]
        mask = torch.zeros(8, 8, device=x.device)
        for row, col in enumerate((0, 5, 2, 7, 4, 1, 6, 3)):
            mask[row, col] = 1
        mask = mask.repeat(H // 8, W // 8).view(1, 1, H, W)
        ov, tv = F.avg_pool2d(ov * mask, block), F.avg_pool2d(tv * mask, block)
    elif sparse:
        sel = lambda v: v[..., 2::4, 2::4]  # 4 pixels per 8x8 block, then 2x2 sum = block
        ov, tv = F.avg_pool2d(sel(ov), 2), F.avg_pool2d(sel(tv), 2)
    else:
        ov, tv = F.avg_pool2d(ov, block), F.avg_pool2d(tv, block)
    while ov.shape[-1] > width:
        ov, tv = F.avg_pool2d(ov, 2), F.avg_pool2d(tv, 2)
    H, W = x.shape[-2:]
    ov = F.interpolate(ov, size=(H, W), mode="bilinear", align_corners=False)
    tv = F.interpolate(tv, size=(H, W), mode="bilinear", align_corners=False)
    return ov / tv.clamp_min(1e-6)


def make_grid(k, r0, lo, hi, width=16, sparse=True, base=0.8):
    def fn(x):
        m = (1 + k * (grid_r1(x, 8, width, sparse) - r0)).clamp(lo, hi)
        return hq_strength_map(x, base * m)
    return fn


def make_tier(fast, k, r0, lo, hi, width=16, base=None, controls=None):
    """Any tier (False HQ, True Fast, 2 Lite) with a per-pixel strength map, by patching candidate_ref.effective."""
    controls = controls or cr.Controls()
    orig = cr.effective

    def fn(x):
        m = (1 + k * (grid_r1(x, 8, width, "rook") - r0)).clamp(lo, hi)
        s, stab, g, mg = orig(controls)
        cr.effective = lambda c: (s * m, stab, g, mg)
        try:
            return cr.spatial(x, controls, fast)
        finally:
            cr.effective = orig
    return fn
