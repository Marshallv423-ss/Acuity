"""Line-by-line torch mirror of Acuity.fx (SDR path). Used for quality benchmarks and checked against the real HLSL on the GPU."""
import torch
import torch.nn.functional as F

K_Q = (4.17, 0.85, 0.27, 0.0775)   # quality (13 taps)
K_F = (4.17, 0.75, 0.2925, 0.0)    # ACUITY_FAST (9 taps)
Q0_RCP = 1.0 / 0.22
EPS = 1e-4
TEMPORAL_M0 = 0.35
LUMA = (0.2126, 0.7152, 0.0722)
# Preset index -> (strength, stability, overshoot, overshoot floor, grain threshold); 0 = custom
PRESETS = {1: (0.50, 0.60, 0.25, 0.04, 0.00), 2: (1.50, 0.90, 0.05, 0.01, 0.00), 3: (0.75, 0.60, 0.10, 0.02, 0.00),
           4: (2.00, 0.90, 0.05, 0.00, 0.02), 5: (0.50, 0.30, 0.05, 0.04, 0.05)}


def luma(x):
    return x[:, 0:1] * LUMA[0] + x[:, 1:2] * LUMA[1] + x[:, 2:3] * LUMA[2]


def acuity_delta(x, strength=1.0, stability=0.90, overshoot=0.015, fast=False, grain=0.0, ov_abs=0.0, preset=0):
    """Mirror of AcuityDelta(): returns (c, delta, crossL[n,s,e,w], allowUp, allowDn, localRange)."""
    if preset in PRESETS:
        strength, stability, overshoot, ov_abs, grain = PRESETS[preset]
    K_CENTER, K_CROSS, K_DIAG, K_FAR = K_F if fast else K_Q
    H, W = x.shape[2], x.shape[3]
    Yp = F.pad(luma(x), (2, 2, 2, 2), mode='replicate')
    L = lambda dx, dy: Yp[:, :, 2 + dy:2 + dy + H, 2 + dx:2 + dx + W]
    c = L(0, 0)
    n, s, e, w = L(0, -1), L(0, 1), L(1, 0), L(-1, 0)
    ne, nw, se, sw = L(1, -1), L(-1, -1), L(1, 1), L(-1, 1)
    cross = (n + s) + (e + w)
    diag = (ne + nw) + (se + sw)
    mn = torch.min(torch.min(torch.min(n, s), torch.min(e, w)), torch.min(torch.min(ne, nw), torch.min(se, sw)))
    mx = torch.max(torch.max(torch.max(n, s), torch.max(e, w)), torch.max(torch.max(ne, nw), torch.max(se, sw)))
    mn, mx = torch.min(mn, c), torch.max(mx, c)
    rng = mx - mn
    nyq = (c - 0.25 * cross).abs() / (rng + EPS)
    gain = strength * (1.0 - stability * (nyq * Q0_RCP).clamp(0, 1))
    if grain > 0:
        gx = 0.25 * ((ne + 2.0 * e + se) - (nw + 2.0 * w + sw))
        gy = 0.25 * ((sw + 2.0 * s + se) - (nw + 2.0 * n + ne))
        g2 = gx * gx + gy * gy + 1e-8
        gain = gain * (g2 / (g2 + grain * grain))
    detail = K_CENTER * c - K_CROSS * cross - K_DIAG * diag
    if not fast:
        detail = detail + K_FAR * ((L(0, -2) + L(0, 2)) + (L(2, 0) + L(-2, 0)))
    delta = gain * detail
    up = (mx - c) + overshoot * rng + ov_abs + EPS
    dn = (c - mn) + overshoot * rng + ov_abs + EPS
    t = delta / torch.where(delta > 0, up, dn)
    t = t * t
    delta = delta * torch.rsqrt(torch.sqrt(1.0 + t * t))
    return c, delta, (n, s, e, w), up, dn, rng


def acuity_apply(x, delta, debug=0):
    if debug == 1:
        return (0.5 + 4.0 * delta).clamp(0, 1).expand_as(x)
    return (x + delta).clamp(0, 1)


def acuity_shader(x, strength=1.0, stability=0.90, overshoot=0.015, debug=0, fast=False, grain=0.0, ov_abs=0.0, preset=0):
    """Single frame (ACUITY_TEMPORAL = 0, or the first frame / any frame without usable history)."""
    c, delta, _, _, _, _ = acuity_delta(x, strength, stability, overshoot, fast, grain, ov_abs, preset)
    return acuity_apply(x, delta, debug)


def _shift(t, dx, dy):
    H, W = t.shape[2], t.shape[3]
    p = F.pad(t, (1, 1, 1, 1), mode='replicate')
    return p[:, :, 1 + dy:1 + dy + H, 1 + dx:1 + dx + W]


def sharpen_pass(x, hist, temporal=0.75, **kw):
    """Mirror of AcuitySharpenPS: returns the RG16F render target (c, stabilised delta) as fp32 tensors (fp16-rounded)."""
    c, delta, (n, s, e, w), up, dn, rng = acuity_delta(x, **kw)
    if temporal > 0 and hist is not None:
        hy, hd = hist
        change = torch.max((c - hy).abs(), torch.max(torch.max((n - _shift(hy, 0, -1)).abs(), (s - _shift(hy, 0, 1)).abs()),
                                                   torch.max((e - _shift(hy, 1, 0)).abs(), (w - _shift(hy, -1, 0)).abs())))
        wgt = temporal * (1.0 - change / ((rng + 1e-3) * TEMPORAL_M0)).clamp(0, 1)
        delta = torch.max(torch.min(torch.lerp(delta, hd, wgt), up), -dn)
    return c.half().float(), delta.half().float()


def acuity_temporal_sequence(frames, temporal=0.75, debug=0, **kw):
    """Mirror of the 3-pass temporal technique over a frame sequence (history starts at zero, like a new texture)."""
    outs, hist = [], None
    for x in frames:
        if hist is None:
            hist = (torch.zeros_like(x[:, :1]), torch.zeros_like(x[:, :1]))
        cur = sharpen_pass(x, hist, temporal, **kw)
        outs.append(acuity_apply(x, cur[1], debug))
        hist = cur
    return outs
