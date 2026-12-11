"""Numerical reference for the experimental ReShade effect."""
from dataclasses import dataclass

import torch

from methods import taps
from spatial_models import EPS, luma_features


@dataclass(frozen=True)
class Controls:
    preset: int = 0
    strength: float = 0.80
    stability: float = 0.73
    grain: float = 0.0
    margin: float = 0.0
    floor: float = 0.0
    debug: int = 0
    temporal: float = 0.65


PRESETS = (
    (0.55, 0.62, 0.0, 0.0), (1.85, 0.82, 0.0, 0.0),
    (0.90, 0.73, 0.0, 0.025), (1.45, 0.73, 0.0, 0.012), (0.80, 0.62, 0.0, 0.0),
)
FITS = {
    False: (3.070841, 0.654235, -0.555077, 0.159068, 0.297029, 0.225806, 0.304537, 0.006757, 1.091284, 0.0),
    True: (2.820149, 0.791350, -0.546891, 0.186700, 0.349638, 0.240263, 0.396613, 0.021262, 0.761288, 0.001248),
}
REC709 = (0.2126, 0.7152, 0.0722)
REC2020 = (0.2627, 0.6780, 0.0593)


def dot_luma(rgb, coeff):
    return rgb[:, :1] * coeff[0] + rgb[:, 1:2] * coeff[1] + rgb[:, 2:3] * coeff[2]


def sanitize(rgb, space):
    if space == 2:
        return torch.nan_to_num(rgb, nan=0, posinf=0, neginf=0).clamp(-65504, 65504)
    return torch.nan_to_num(rgb, nan=0).clamp(0, 1)


SCRGB_TAIL = True  # P22 scRGB working-luma tail (ACUITY_SCRGB_TAIL=1); False = P21


def perceptual_luma(rgb, space):
    luma = dot_luma(sanitize(rgb, space), REC2020 if space in (3, 4) else REC709)
    if space == 2:
        root = luma.clamp_min(0).sqrt()
        if SCRGB_TAIL:  # P22: ln(Y) / 8 above 80 nits (C1 join; shader 0.0866434 log2(Y))
            return torch.where(root <= 1, root / (1.0 + root), 0.5 + 0.0866434 * torch.log2(luma.clamp_min(1)))
        return root / (1.0 + root)
    return luma


def decode_hdr(x, space):
    x = x.clamp(0, 1)
    if space == 3:
        p = x.pow(1 / 78.84375)
        return ((p - 0.8359375).clamp_min(0) / (18.8515625 - 18.6875 * p).clamp_min(1e-6)).pow(1 / 0.1593017578125)
    if space == 4:
        return torch.where(x <= 0.5, x * x / 3, (((x - 0.55991073) / 0.17883277).exp() + 0.28466892) / 12)
    raise ValueError(space)


def encode_hdr(x, space):
    x = x.clamp(0, 1)
    if space == 3:
        p = x.pow(0.1593017578125)
        return ((0.8359375 + 18.8515625 * p) / (1 + 18.6875 * p)).pow(78.84375)
    if space == 4:
        return torch.where(x <= 1 / 12, (3 * x).sqrt(),
                           0.17883277 * (12 * x - 0.28466892).clamp_min(1e-6).log() + 0.55991073)
    raise ValueError(space)


PROT_GAMMA = 0.0  # H5: fine-pattern protection x clamp(1 - gamma * (m - 1), PROT_FLOOR, 1) from regional softness m
PROT_FLOOR = 0.0
PROT_MAP = None
PEAK_SOFT = None  # H9 research toggle: (rho0, tau) or None
PEAK_REGIONAL = (0.5, 0.5)  # H11, shipping in P8: allowance x clamp((m - 0.5) / 0.5) when ADAPTIVE; None disables
# P9 band term (phase 9): (gain per strength, noise-floor multiple, q of the 5x5 separable [q/2,q/2,1-2q,q/2,q/2] blur).
# amount = w * amount_P8 + (1 - w) * K * strength * (1 - stability * nyquist) * support_band * (y - blur(y)),
# w = the P8 gate clamp(2m - 1). The Nyquist cue and Stability are the pixel term's own (H19, P10).
BAND = (4.0, 3.0, 0.2)  # P10 (H19): K = 4 with the Stability x Nyquist protection; P9 was (1.875, 3.0, 0.2) without it


def band_highpass(y, q):
    """y - blur(y), 25 taps with replicate borders, summed in the shader's order."""
    if BAND_SIGMA:  # H23 research toggle: separable 5-tap Gaussian blur of the given sigma instead of the q kernel
        import math
        w = [math.exp(-k * k / (2 * BAND_SIGMA ** 2)) for k in (-2, -1, 0, 1, 2)]; w = [v / sum(w) for v in w]
        t = taps(y, 2)
        return t(0, 0) - sum(w[i + 2] * w[j + 2] * t(i, j) for i in range(-2, 3) for j in range(-2, 3))
    t = taps(y, 2)
    a, o = (1 - 2 * q) * (q / 2), (q / 2) * (q / 2)
    axis = (t(0, -1) + t(0, 1)) + (t(-1, 0) + t(1, 0)) + ((t(0, -2) + t(0, 2)) + (t(-2, 0) + t(2, 0)))
    off = ((t(-1, -1) + t(1, -1)) + (t(-1, 1) + t(1, 1))) + ((t(-2, -1) + t(2, -1)) + (t(-2, 1) + t(2, 1))) +           ((t(-1, -2) + t(1, -2)) + (t(-1, 2) + t(1, 2))) + ((t(-2, -2) + t(2, -2)) + (t(-2, 2) + t(2, 2)))
    c = t(0, 0)
    return c - ((1 - 2 * q) ** 2 * c + a * axis + o * off)
BAND_SIGMA = None  # H23: Gaussian band kernel sigma (None = shipping q kernel)
BAND_HP = None  # NG (2026-12-02) research toggle: callable(y) -> replacement for band_highpass(y, q) in every tier; None = shipping
LITE_KERNEL = None  # H25 (W17): 5x5 blur weights (rows y, cols x, centre [2][2]) for Lite's band term; None = shipping
QUIET_POOL = 1  # H2: blocks pooled k x k before the regional minimum (1 = shipping)
SUPPORT_CURV = 0.0  # H1: weight of the 4-neighbour Laplacian in the grain-support structure energy
SUPPORT_POOL = None  # P21 N1 research: (k, alpha): grain support from the (2k+1)^2 mean of edge^2 minus alpha x threshold^2 (Wiener); None = shipping
LOCAL_GATE = None  # P21 M1 research: per-pixel band blend: ("max", p): w = max(w, confidence^p); ("mul", p): w = w x confidence^p; None = shipping
SUPPORT_CORR = None  # P21 X1 research: (lo, hi, k): grain support x [1 - (1 - f)(1 - s)], f = ramp of the max directional lag-1 correlation of the Laplacian residual (3x3 pooled) from lo to hi, s = lap energy / (lap energy + k x 1.25 T^2); None = shipping
SCRGB_GAIN = True  # P19: scRGB luma change as a capped luminance gain; False = P18 and earlier (equal shift of R, G, B)
GAMUT = "clamp"  # SDR out-of-cube handling: "clamp" (limit the luma shift; P7) or "compress" (chroma toward the target; P6 and earlier)


def set_luma(rgb, luma, target):
    high, low = rgb.amax(1, keepdim=True), rgb.amin(1, keepdim=True)
    white = (1 - target) / (high - luma).clamp_min(1e-7)
    black = target / (luma - low).clamp_min(1e-7)
    highlight = torch.where(white < 1, 1 - white * (high - rgb), rgb + (target - luma))
    return torch.where(black < white.clamp(max=1), black * (rgb - low), highlight).clamp(0, 1)


def apply(rgb, luma, delta, confidence, space=1, debug=0):
    if debug:
        value = (0.5 + 4 * delta).clamp(0, 1) if debug == 1 else confidence
        return value.expand_as(rgb)
    rgb = sanitize(rgb, space)
    if space == 2:
        if SCRGB_TAIL:  # P22: inverse of the logarithmic tail; target capped at Y = 65504
            target = (luma + delta).clamp(0, 1.886233)
            inv = lambda v: torch.where(v <= 0.5, v / (1 - v.clamp(max=0.5)), torch.exp2(5.7707802 * (v.clamp_min(0.5) - 0.5)))
            root0, root1 = inv(luma), inv(target)
        else:
            target = (luma + delta).clamp(0, 0.996105)
            root0 = luma / (1 - luma).clamp_min(0.003895)
            root1 = target / (1 - target)
        limit = 0.6 * root0.square() + 0.018
        shift = ((root1 - root0) * (root1 + root0)).clamp(-limit, limit)
        if SCRGB_GAIN:  # P19: luminance gain (keeps chromaticity), at most 2x; the rest added equally
            lum = root0.square()
            gain = torch.where(lum > 0, ((lum + shift) / lum.clamp_min(1e-30)).clamp(0, 2), torch.ones_like(lum))
            out = (rgb * gain + (lum + shift - gain * lum).clamp_min(0)).clamp(-65504, 65504)
        else:
            out = (rgb + shift).clamp(-65504, 65504)
    elif space in (3, 4):
        linear = decode_hdr(rgb, space)
        center = dot_luma(linear, REC2020)
        target = decode_hdr(encode_hdr(center, space) + delta, space)
        gain = torch.minimum((target / center.clamp_min(1e-7)).clamp(0.60, 1.60),
                             1 / linear.amax(1, keepdim=True).clamp_min(1e-7))
        out = encode_hdr(linear * gain, space).clamp(0, 1)
    elif GAMUT == "clamp":
        # Luma shift limited to the RGB cube: chroma (R-Y, B-Y) is kept exactly.
        out = (rgb + torch.minimum(torch.maximum(delta, -rgb.amin(1, keepdim=True)), 1 - rgb.amax(1, keepdim=True))).clamp(0, 1)
    else:
        out = set_luma(rgb, luma, (luma + delta).clamp(0, 1))
    return torch.where(delta.abs() < 1e-8, rgb, out)


def effective(controls):
    if controls.preset > 0:
        values = PRESETS[min(controls.preset, len(PRESETS)) - 1]
    else:
        values = (controls.strength, controls.stability, controls.grain, controls.margin)
    return tuple(min(max(v, 0.0), top) for v, top in zip(values, (4.0, 1.0, 0.1, 0.2), strict=True))


PEAK_GATE = 0.3
GATE_OPEN = (0.5, 0.5)  # H22: HQ/Fast band/pixel switch w = clamp((m - m0) / tau); (0.5, 0.5) = shipping, large m0 = band everywhere
LIMIT_POOL = 0      # H21: limiter attenuation pooled over a (2k+1)^2 neighbourhood; 0 = per-pixel (shipping)
LIMIT_MODE = "max"  # "max" (neighbourhood max ratio, then per-pixel) or "rms"
LIMIT_GAIN = 1.0    # H21: extra pre-limit gain so the pooled limiter can be compared at matched intensity
GROWTH_RULE = True  # P20 temporal: no blending toward a smaller same-sign history; False = P19
PEAK_CEILING = True  # P21 (ACUITY_PEAK_CEILING): cap the HQ peak allowance by the blurred-line model; False = P20
LIMIT_SP = None     # P17-SM: (S0, p) scales the limiter allowance by (Strength / S0)^p above S0; None = shipping
DETAIL_HP = None    # P17-D8: callable(y, detail) -> replacement pixel-scale detail map (HQ/Fast analyze); None = shipping
LIMIT_R5 = 0.0      # P17-SL: blend the band term's limit range toward the 5x5 extremes by LIMIT_R5 x (1 - gate); 0 = shipping
BAND_CONTRAST = None  # H24 (W1): band gain x 1 / (1 + (span / c0)^p) with (c0, p); None = shipping (no contrast taper)
USE_PEAK_GATE = True    # False reproduces the Codex frozen candidate
HQ_GREEN_CUE = True     # False reproduces the Codex frozen candidate
HQ_TRIPLETS = [((-1, -1), (0, -1), (1, -1)), ((-1, 0), (0, 0), (1, 0)), ((-1, 1), (0, 1), (1, 1)),
               ((-1, -1), (-1, 0), (-1, 1)), ((0, -1), (0, 0), (0, 1)), ((1, -1), (1, 0), (1, 1)),
               ((-2, 0), (-1, 0), (0, 0)), ((0, 0), (1, 0), (2, 0)), ((0, -2), (0, -1), (0, 0)), ((0, 0), (0, 1), (0, 2)),
               ((-2, -1), (-1, -1), (0, -1)), ((0, -1), (1, -1), (2, -1)), ((-2, 1), (-1, 1), (0, 1)), ((0, 1), (1, 1), (2, 1)),
               ((-1, -2), (-1, -1), (-1, 0)), ((-1, 0), (-1, 1), (-1, 2)), ((1, -2), (1, -1), (1, 0)), ((1, 0), (1, 1), (1, 2))]


def hq_overlap_ratio(q):
    """2 * sum(min(|a|,|b|) for same-signed slopes) / (total variation + 9 eps) over the 18 HQ triplets."""
    t = taps(q, 2)
    overlap = total = 0
    for l, m, r in HQ_TRIPLETS:
        a, b = t(*m) - t(*l), t(*r) - t(*m)
        overlap = overlap + torch.where(a * b > 0, torch.minimum(a.abs(), b.abs()), torch.zeros_like(a))
        total = total + a.abs() + b.abs()
    return 2 * overlap / (total + 9 * EPS)


# ACUITY_ADAPTIVE: 0 fixed (60aeb21); 1 regional noise floor only (Strength absolute); 2 also regional strength (P5).
ADAPTIVE = int(__import__("os").environ.get("ACUITY_ADAPTIVE", "1"))
ADAPT_SLOPE, ADAPT_PIVOT, ADAPT_LOW, ADAPT_HIGH = 4.0, 0.45, 0.5, 2.0
ROOK = (0, 5, 2, 7, 4, 1, 6, 3)  # column (5 * row) & 7: one sample per row and column of each 8x8 block
SAMPLES = ((0, 1), (3, 5), (4, 2), (7, 6))  # (row, column) sites per 8x8 block (AcuityBlockPS)


def slope_cue(rgb, space):
    return perceptual_luma(rgb, space) if space == 2 else sanitize(rgb, space)[:, 1:2].clamp(0, 1)


ADAPT_FLAT, NOISE_GAIN = 1e-4, 1.0


def _bilinear_cells(cells, h, w):
    """Hardware bilinear (tex2Dlod, LINEAR, CLAMP) at uv = (pix + 0.5) / 64 / cells, exact weights.
    The shader adds 1/1024 texel so that 8-bit filter weights quantize exactly to these multiples of 1/128."""
    ch, cw = cells.shape[-2:]
    dev = cells.device
    u = (torch.arange(w, device=dev, dtype=torch.float32) + 0.5) / 64 - 0.5
    v = (torch.arange(h, device=dev, dtype=torch.float32) + 0.5) / 64 - 0.5
    u0, v0 = u.floor(), v.floor()
    fu, fv = (u - u0).view(1, 1, 1, w), (v - v0).view(1, 1, h, 1)
    x0, x1 = u0.long().clamp(0, cw - 1), (u0.long() + 1).clamp(0, cw - 1)
    y0, y1 = v0.long().clamp(0, ch - 1), (v0.long() + 1).clamp(0, ch - 1)
    g = lambda yy, xx: cells[:, :, yy][:, :, :, xx]
    return torch.lerp(torch.lerp(g(y0, x0), g(y0, x1), fu), torch.lerp(g(y1, x0), g(y1, x1), fu), fv)


def regional(rgb, space=1):
    """Shader passes Block (4 sites per 8x8 block: overlap, TV, |2x2 checker| sums, site count), Cell (64x64:
    TV-weighted ratio or the pivot if nearly flat; noise floor = quietest block's mean |checker|) and Scale (median
    ratio of the 3x3 cells -> multiplier), then one bilinear lookup. Returns (multiplier, noise floor) maps."""
    F = torch.nn.functional
    q = slope_cue(rgb, space)
    n, _, h, w = q.shape
    p = F.pad(q, (1, 1, 1, 1), mode="replicate")
    t = lambda dx, dy: p[:, :, 1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
    ov = tv = 0
    for (lx, ly), (rx, ry) in (((-1, 0), (1, 0)), ((0, -1), (0, 1))):
        a, b = q - t(lx, ly), t(rx, ry) - q
        ov = ov + torch.where(a * b > 0, torch.minimum(a.abs(), b.abs()), torch.zeros_like(a))
        tv = tv + a.abs() + b.abs()
    chk = ((t(-1, -1) - t(0, -1)) - (t(-1, 0) - q)).abs() + ((q - t(1, 0)) - (t(0, 1) - t(1, 1))).abs()
    mask = torch.zeros(8, 8, device=q.device)
    for row, col in SAMPLES:
        mask[row, col] = 1
    bh, bw = (h + 7) // 8, (w + 7) // 8
    ch, cw = (bh + 7) // 8, (bw + 7) // 8
    mask = mask.repeat(bh, bw)[:h, :w].expand_as(q)
    stats = torch.cat((ov * mask, tv * mask, chk * mask, mask), 1)
    blocks = F.avg_pool2d(F.pad(stats, (0, 8 * bw - w, 0, 8 * bh - h)), 8, divisor_override=1)
    valid = blocks[:, 3:] > 0
    sums = F.avg_pool2d(F.pad(blocks[:, :2] * valid, (0, 8 * cw - bw, 0, 8 * ch - bh)), 8, divisor_override=1)
    ratio = torch.where(sums[:, 1:] > ADAPT_FLAT, 2 * sums[:, :1] / sums[:, 1:].clamp_min(1e-30),
                        torch.full_like(sums[:, 1:], ADAPT_PIVOT))
    if QUIET_POOL > 1:  # H2: pool k x k blocks before the minimum (less bias and variance, coarser search)
        k = QUIET_POOL
        pooled = F.avg_pool2d(F.pad(blocks[:, 2:4], (0, 8 * cw - bw, 0, 8 * ch - bh)), k, divisor_override=1)
        quiet = torch.where(pooled[:, 1:] > 0, pooled[:, :1] / (2 * pooled[:, 1:]).clamp_min(1e-30), torch.full_like(pooled[:, 1:], 1e6))
        quiet = -F.max_pool2d(-quiet, 8 // k)
    else:
        quiet = torch.where(valid, blocks[:, 2:3] / (2 * blocks[:, 3:]).clamp_min(1e-30), torch.full_like(valid, 1e6, dtype=q.dtype))
        quiet = -F.max_pool2d(F.pad(-quiet, (0, 8 * cw - bw, 0, 8 * ch - bh), value=-1e6), 8)
    quiet = torch.where(quiet < 1e5, quiet, torch.zeros_like(quiet))
    med = F.unfold(F.pad(ratio, (1, 1, 1, 1), mode="replicate"), 3).median(1).values.view_as(ratio)
    m = (1 + ADAPT_SLOPE * (med - ADAPT_PIVOT)).clamp(ADAPT_LOW, ADAPT_HIGH)
    return _bilinear_cells(m, h, w), _bilinear_cells(quiet, h, w)


def regional_multiplier(rgb, space=1):
    return regional(rgb, space)[0]


def scale_map(rgb, space):
    """(strength multiplier, noise floor) or the fixed-strength (1, 0)."""
    if not ADAPTIVE:
        return 1.0, 0.0
    m, quiet = regional(rgb, space)
    return (m if int(ADAPTIVE) >= 2 else 1.0), NOISE_GAIN * quiet


def protection_scale(rgb, space):
    """H5: relax the fine-pattern protection in regions measured as soft (regional multiplier m > 1)."""
    if PROT_MAP is not None:  # H6: externally supplied per-pixel protection scale (oracle experiments)
        return PROT_MAP
    if not PROT_GAMMA:
        return 1.0
    m = regional(rgb, space)[0]
    return (1 - PROT_GAMMA * (m - 1)).clamp(PROT_FLOOR, 1)


def analyze(rgb, controls=Controls(), fast=False, space=1):
    y = perceptual_luma(rgb, space)
    feature = luma_features(y, 2, "overlap" if fast else "overlap-wide")
    c, lo, hi, dx, dy, diag, _, _, far, coarse, ratio = feature
    if not fast and HQ_GREEN_CUE:
        # HQ evaluates the slope-overlap ratio on green code values (perceptual luma for scRGB).
        ratio = hq_overlap_ratio(slope_cue(rgb, space))
    span = hi - lo
    k1, k2, k3, freq, base, ratio_min, transition, margin, peaks, grain = FITS[fast]
    strength, stability, grain_adjust, margin_adjust = effective(controls)
    confidence = ((ratio - ratio_min) / transition).clamp(0, 1)
    near = 0.5 * (dx + dy)
    nyquist = (near.abs() / ((EPS + span) * freq)).clamp(0, 1)
    m, noise = scale_map(rgb, space)
    gain = (strength * m) * (1 - stability * protection_scale(rgb, space) * nyquist) * (base + (1 - base) * confidence)
    t = taps(y, 1)
    n, s, w, e = t(0, -1), t(0, 1), t(-1, 0), t(1, 0)
    support = coarse.square() / (coarse.square() + grain * grain + 1e-8) if fast else 1
    threshold2 = grain_adjust * grain_adjust + noise * noise  # grain threshold raised to the regional noise floor
    if torch.is_tensor(threshold2) or threshold2 > 0:
        edge = 0.25 * ((e - w).abs() + (s - n).abs())
        if SUPPORT_CURV:
            edge = (edge.square() + (SUPPORT_CURV * (c - 0.25 * ((n + s) + (w + e)))).square()).sqrt()
        threshold2 = torch.as_tensor(threshold2, device=y.device, dtype=y.dtype)
        if SUPPORT_POOL:
            import torch.nn.functional as F
            k = SUPPORT_POOL[0]
            if len(SUPPORT_POOL) > 3 and SUPPORT_POOL[3] == "lapx":  # N2x: Laplacian energy pooled over the centre and 1 px cross (shader taps)
                lap = c - 0.25 * ((n + s) + (w + e))
                lp = F.pad(lap, (1, 1, 1, 1), mode="replicate")
                h_, w_ = lap.shape[-2:]
                energy = (lap.square() + lp[..., 0:h_, 1:w_ + 1].square() + lp[..., 2:h_ + 2, 1:w_ + 1].square() + lp[..., 1:h_ + 1, 0:w_].square() + lp[..., 1:h_ + 1, 2:w_ + 2].square()) / 5
                t2 = 1.25 * threshold2
            elif len(SUPPORT_POOL) > 3 and SUPPORT_POOL[3] == "lap":  # N2: curvature energy (zero on ramps); white-noise Laplacian variance 1.25 sigma^2
                lap = c - 0.25 * ((n + s) + (w + e))
                energy = F.avg_pool2d(F.pad(lap.square(), (k, k, k, k), mode="replicate"), 2 * k + 1, 1)
                t2 = 1.25 * threshold2
            else:
                energy = F.avg_pool2d(F.pad(edge.square(), (k, k, k, k), mode="replicate"), 2 * k + 1, 1)
                t2 = threshold2
            energy = (energy - SUPPORT_POOL[1] * t2).clamp_min(0)
            support = support * torch.where(threshold2 > 0, (energy + 1e-12) / (energy + t2 + 1e-12), torch.ones_like(edge))
        else:
            support = support * torch.where(threshold2 > 0, (edge.square() + 1e-12) / (edge.square() + threshold2 + 1e-12), torch.ones_like(edge))
        if SUPPORT_CORR:
            import torch.nn.functional as F
            lap = c - 0.25 * ((n + s) + (w + e))
            lp = F.pad(lap, (1, 1, 1, 1), mode="replicate"); h_, w_ = lap.shape[-2:]
            r_ = SUPPORT_CORR[3] if len(SUPPORT_CORR) > 3 else 1
            box = lambda v: F.avg_pool2d(F.pad(v, (r_, r_, r_, r_), mode="replicate"), 2 * r_ + 1, 1)
            den = box(lap.square()) + 1e-12
            corr = None
            for dy_, dx_ in ((0, 1), (1, 0), (1, 1), (1, -1)):
                sh = lp[..., 1 + dy_:1 + dy_ + h_, 1 + dx_:1 + dx_ + w_]
                cd = box(lap * sh) / den
                corr = cd if corr is None else torch.maximum(corr, cd)
            f = ((corr - SUPPORT_CORR[0]) / (SUPPORT_CORR[1] - SUPPORT_CORR[0])).clamp(0, 1)
            sig = den / (den + SUPPORT_CORR[2] * 1.25 * threshold2 + 1e-12)
            support = support * torch.where(threshold2 > 0, 1 - (1 - f) * (1 - sig), torch.ones_like(den))
    detail = k1 * near + k2 * diag + k3 * far
    if DETAIL_HP is not None: detail = DETAIL_HP(y, detail)  # P17-D8 research toggle
    amount = gain * support * detail
    if BAND is not None and ADAPTIVE:  # P9: band term where the region reads sharp (w < 1)
        mreg, quiet = regional(rgb, space)
        wgt = ((mreg - GATE_OPEN[0]) / GATE_OPEN[1]).clamp(0, 1)
        if LOCAL_GATE is not None:
            cp = confidence ** LOCAL_GATE[1]
            if LOCAL_GATE[0] == "mulq":  # M1q: band routing ramped in by the regional noise floor (codes lo..hi)
                tq = ((quiet * 255 - LOCAL_GATE[2]) / (LOCAL_GATE[3] - LOCAL_GATE[2])).clamp(0, 1)
                wgt = wgt * (1 - tq + tq * cp)
            else:
                wgt = torch.maximum(wgt, cp) if LOCAL_GATE[0] == "max" else wgt * cp
        edge = 0.25 * ((e - w).abs() + (s - n).abs())
        band2 = grain_adjust * grain_adjust + (BAND[1] * NOISE_GAIN * quiet).square()
        ub = BAND[0] * (strength * m) * (1 - stability * nyquist) * (BAND_HP(y) if BAND_HP else band_highpass(y, BAND[2])) * (edge.square() + 1e-12) / (edge.square() + band2 + 1e-12)
        if SUPPORT_POOL and len(SUPPORT_POOL) > 2 and SUPPORT_POOL[2]:  # N1b: the same pooled support on the band term
            import torch.nn.functional as F
            k = SUPPORT_POOL[0]
            energy = F.avg_pool2d(F.pad(edge.square(), (k, k, k, k), mode="replicate"), 2 * k + 1, 1)
            energy = (energy - SUPPORT_POOL[1] * band2).clamp_min(0)
            ub = ub * (edge.square() + band2 + 1e-12) / (edge.square() + 1e-12) * energy / (energy + band2 + 1e-12)
        if BAND_CONTRAST: ub = ub / (1 + (span / BAND_CONTRAST[0]) ** BAND_CONTRAST[1])
        amount = torch.where(wgt < 1, amount * wgt + ub * (1 - wgt), amount)
    extra = (margin + margin_adjust) * span
    if controls.preset == 0:
        extra = extra + min(max(controls.floor, 0.0), 0.05)
    # Peak allowance only where the centre rises above (dips below) both neighbours on an axis or diagonal.
    ne, nw, se, sw = t(1, -1), t(-1, -1), t(1, 1), t(-1, 1)
    peak_up = torch.maximum(torch.maximum(c - torch.maximum(w, e), c - torch.maximum(n, s)),
                            torch.maximum(c - torch.maximum(nw, se), c - torch.maximum(ne, sw)))
    peak_dn = torch.maximum(torch.maximum(torch.minimum(w, e) - c, torch.minimum(n, s) - c),
                            torch.maximum(torch.minimum(nw, se) - c, torch.minimum(ne, sw) - c))
    scale = 1.0 / (PEAK_GATE * span + EPS)
    allowance = peaks * confidence * support * far.abs()
    if PEAK_SOFT is not None:  # H9: open the allowance only on soft (unresolved) peaks; a resolved peak has rho ~ 0.25
        rho = 0.5 * far.abs() / (dx.abs() + dy.abs() + EPS)
        allowance = allowance * ((rho - PEAK_SOFT[0]) / PEAK_SOFT[1]).clamp(0, 1)
    if PEAK_REGIONAL is not None and ADAPTIVE:  # H11 (P8): open the allowance only in regions measured soft (regional m)
        allowance = allowance * ((regional(rgb, space)[0] - PEAK_REGIONAL[0]) / PEAK_REGIONAL[1]).clamp(0, 1)
    if PEAK_CEILING and not fast:  # P21: supported-peak ceiling from a blurred-thin-line model (HQ, Acuity.fx)
        t2 = taps(y, 2)
        bg_h, bg_v = 0.5 * (t2(-2, 0) + t2(2, 0)), 0.5 * (t2(0, -2) + t2(0, 2))
        h0_h, h1_h, h0_v, h1_v = c - bg_h, 0.5 * (w + e) - bg_h, c - bg_v, 0.5 * (n + s) - bg_v
        use_h = h0_h.abs() >= h0_v.abs()
        h0, h1 = torch.where(use_h, h0_h, h0_v), torch.where(use_h, h1_h, h1_v)
        q = (h1 / (h0 + torch.where(h0 >= 0, 1e-6, -1e-6))).clamp(0, 1)
        sigma = (0.5 / (-torch.log(q.clamp(min=1e-4))).clamp(min=1e-3)).sqrt()
        allowance = torch.minimum(allowance * torch.ones_like(c), h0.abs() * (2.5066 * sigma - 1.0).clamp(min=0))
    gate_up = (peak_up * scale).clamp(0, 1) if USE_PEAK_GATE else 1.0
    gate_dn = (peak_dn * scale).clamp(0, 1) if USE_PEAK_GATE else 1.0
    if LIMIT_R5 and BAND is not None and ADAPTIVE:  # P17-SL research toggle: band-term pixels limited by the 5x5 range
        import torch.nn.functional as F
        yp = F.pad(y, (2, 2, 2, 2), mode="replicate")
        hi5, lo5 = F.max_pool2d(yp, 5, 1), -F.max_pool2d(-yp, 5, 1)
        f = LIMIT_R5 * (1 - wgt)
        hi, lo = hi + f * (hi5 - hi), lo + f * (lo5 - lo)
    upper = (hi - c) + extra + allowance * gate_up + EPS
    lower = (c - lo) + extra + allowance * gate_dn + EPS
    if LIMIT_SP is not None and strength > LIMIT_SP[0]:  # P17-SM research toggle: allowance x (S / S0)^p above S0
        f = (strength / LIMIT_SP[0]) ** LIMIT_SP[1]
        if len(LIMIT_SP) > 2 and LIMIT_SP[2]:  # structure-aware: only peaks/ridges (peak gate) get the extra allowance
            gu = (peak_up * scale).clamp(0, 1); gd = (peak_dn * scale).clamp(0, 1)
            upper, lower = upper * (1 + (f - 1) * gu), lower * (1 + (f - 1) * gd)
        else:
            upper, lower = upper * f, lower * f
    ratio = amount / torch.where(amount >= 0, upper, lower)
    if LIMIT_POOL:  # H21 research toggle: share the limiter's attenuation over a neighbourhood (0 = shipping per-pixel)
        import torch.nn.functional as F
        k = 2 * LIMIT_POOL + 1
        amount = amount * LIMIT_GAIN
        r = ratio.abs()
        pooled = F.max_pool2d(r, k, 1, LIMIT_POOL) if LIMIT_MODE.startswith("max") else F.avg_pool2d(r.square(), k, 1, LIMIT_POOL, count_include_pad=False).sqrt()
        amount = amount * torch.rsqrt((1 + pooled.square().square()).sqrt())
        if LIMIT_MODE == "max1":  # pooled max >= |ratio| already keeps |delta| below the limit
            return c, amount, confidence, span, (n, s, w, e), upper, lower
        ratio = amount / torch.where(amount >= 0, upper, lower)
    normalized = ratio.square()
    attenuation = torch.rsqrt((1 + normalized.square()).sqrt())
    global LAST_CLIP
    LAST_CLIP = 1 - attenuation  # debug view 5
    delta = amount * attenuation
    return c, delta, confidence, span, (n, s, w, e), upper, lower


def lite_delta(rgb, controls=Controls(), space=1):
    """Lite tier (ACUITY_FAST=2): 5-texel Laplacian, Nyquist protection and smooth range limit."""
    y = perceptual_luma(rgb, space)
    t = taps(y, 1)
    c = t(0, 0)
    n, s, w, e = t(0, -1), t(0, 1), t(-1, 0), t(1, 0)
    lap = c - 0.25 * ((n + s) + (w + e))
    row = torch.cat([n, s, w, e, c], 1)
    lo, hi = row.amin(1, keepdim=True), row.amax(1, keepdim=True)
    span = hi - lo
    strength, stability, grain_adjust, margin_adjust = effective(controls)
    nyquist = (lap.abs() / (span + EPS) * (1.0 / 0.22)).clamp(0, 1)
    m, noise = scale_map(rgb, space)
    gain = (3.75 * strength * m) * (1 - min(max(stability + 0.17, 0.0), 1.0) * protection_scale(rgb, space) * nyquist)
    threshold2 = grain_adjust * grain_adjust + noise * noise
    if torch.is_tensor(threshold2) or threshold2 > 0:
        edge = 0.25 * ((e - w).abs() + (s - n).abs())
        if SUPPORT_CURV:
            edge = (edge.square() + (SUPPORT_CURV * lap).square()).sqrt()
        threshold2 = torch.as_tensor(threshold2, device=y.device, dtype=y.dtype)
        gain = gain * torch.where(threshold2 > 0, (edge.square() + 1e-12) / (edge.square() + threshold2 + 1e-12), torch.ones_like(edge))
    delta = gain * lap
    if BAND is not None and ADAPTIVE:  # P11: band term where the region reads sharp (see analyze)
        mreg, quiet = regional(rgb, space)
        wgt = ((mreg - 0.5) / 0.5).clamp(0, 1)
        edge = 0.25 * ((e - w).abs() + (s - n).abs())
        band2 = grain_adjust * grain_adjust + (BAND[1] * NOISE_GAIN * quiet).square()
        hp = BAND_HP(y) if BAND_HP else band_highpass(y, BAND[2]) if LITE_KERNEL is None or space == 2 else (lambda t2: t2(0, 0) - sum(float(LITE_KERNEL[j + 2][i + 2]) * t2(i, j) for i in range(-2, 3) for j in range(-2, 3) if LITE_KERNEL[j + 2][i + 2]))(taps(y, 2))
        ub = (BAND[0] * strength * m) * (1 - min(max(stability + 0.17, 0.0), 1.0) * nyquist) * hp
        ub = ub * (edge.square() + 1e-12) / (edge.square() + band2 + 1e-12)
        if BAND_CONTRAST: ub = ub / (1 + (span / BAND_CONTRAST[0]) ** BAND_CONTRAST[1])
        delta = torch.where(wgt < 1, delta * wgt + ub * (1 - wgt), delta)
    extra = (0.015 + margin_adjust) * span
    if controls.preset == 0:
        extra = extra + min(max(controls.floor, 0.0), 0.05)
    limit = torch.where(delta > 0, hi - c, c - lo) + extra + EPS
    normalized = (delta / limit).square()
    attenuation = torch.rsqrt((1 + normalized.square()).sqrt())
    global LAST_CLIP
    LAST_CLIP = 1 - attenuation  # debug view 5
    return c, delta * attenuation


LAST_CLIP = None  # limiter attenuation 1 - |limited| / |raw| of the last analyze / lite_delta call (debug view 5)


def softness_gate(rgb, space=1):
    """Debug view 3 (P13): the regional softness gate w = saturate(2m - 1); 1 without the regional passes."""
    if BAND is None or not ADAPTIVE:
        return torch.ones_like(rgb[:, :1])
    return ((regional(rgb, space)[0] - 0.5) / 0.5).clamp(0, 1)


def debug_value(rgb, confidence, debug, space=1):
    """Debug views 3-5 (P14): softness gate, regional noise floor (white = 8 codes), limiter attenuation."""
    if debug == 3:
        return softness_gate(rgb, space)
    if debug == 4:
        if not ADAPTIVE:
            return torch.zeros_like(rgb[:, :1])
        return (32 * NOISE_GAIN * regional(rgb, space)[1]).clamp(0, 1)
    if debug == 5:
        return LAST_CLIP
    return confidence


def spatial(image, controls=Controls(), fast=False, space=1):
    if fast == 2:
        c, delta = lite_delta(image[:, :3], controls, space)
        if space == 1 and not controls.debug:  # Lite applies the luma shift additively in SDR
            rgb = sanitize(image[:, :3], space)
            if GAMUT == "clamp":
                delta = torch.minimum(torch.maximum(delta, -rgb.amin(1, keepdim=True)), 1 - rgb.amax(1, keepdim=True))
            out = torch.where(delta.abs() < 1e-8, rgb, (rgb + delta).clamp(0, 1))
        else:
            out = apply(image[:, :3], c, delta, debug_value(image[:, :3], torch.ones_like(c), controls.debug, space), space, controls.debug)
        return torch.cat((out, image[:, 3:]), dim=1)
    c, delta, confidence, *_ = analyze(image[:, :3], controls, fast, space)
    confidence = debug_value(image[:, :3], confidence, controls.debug, space)
    out = apply(image[:, :3], c, delta, confidence, space, controls.debug)
    return torch.cat((out, image[:, 3:]), dim=1)


def half_toward_zero(x):
    """Match D3D11 f32tof16, which truncates on the tested device."""
    rounded = x.half()
    closer = torch.nextafter(rounded, torch.zeros_like(rounded))
    return torch.where(rounded.float().abs() > x.abs(), closer, rounded).float()


def sequence(frames, settings, fast=False, space=1):
    output = []
    prev_luma = prev_delta = prev_key = prev_frame = None
    for image, (controls, current_frame, ms) in zip(frames, settings, strict=True):
        c, delta, confidence, span, neighbors, upper, lower = analyze(image[:, :3], controls, fast, space)
        key = effective(controls) + (controls.floor, controls.temporal, controls.debug)
        if (prev_frame == current_frame - 1 and prev_key == key and controls.temporal > 0
                and effective(controls)[0] > 0 and controls.debug < 2):
            change = (c - prev_luma).abs()
            t = taps(prev_luma, 1)
            for current, previous in zip(neighbors, (t(0, -1), t(0, 1), t(-1, 0), t(1, 0)), strict=True):
                change = torch.maximum(change, (current - previous).abs())
            tolerance = (0.002 + 0.35 * span).clamp(max=0.07)
            match = (1 - change / tolerance).clamp(0, 1)
            half_life = (70.77 * min(1, controls.temporal) * match).clamp_min(1e-3)
            weight = torch.exp2(-min(max(ms, 1.0), 160.0) / half_life)
            radius = (0.0015 + 0.16 * span).clamp(max=0.032)
            if GROWTH_RULE:  # P20: a correction that grows with the same sign is taken as it is
                weight = torch.where((prev_delta * delta > 0) & (prev_delta.abs() < delta.abs()), torch.zeros_like(delta), weight)
            delta = (delta + weight * (prev_delta - delta).clamp(-radius, radius)).clamp(-lower, upper)
        payload = debug_value(image[:, :3], confidence, controls.debug, space) if controls.debug >= 2 else delta
        prev_luma, prev_delta = half_toward_zero(c), half_toward_zero(payload)
        out = apply(image[:, :3], c, prev_delta, prev_delta, space, controls.debug)
        output.append(torch.cat((out, image[:, 3:]), dim=1))
        prev_key, prev_frame = key, current_frame
    return output
