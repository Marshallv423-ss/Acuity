"""Faithful torch ports of competing sharpeners (sharpen-only modes).
Sources: AMD FidelityFX CAS (ffx_cas.h / ReShade CAS.fx), AMD FSR1 RCAS (ffx_fsr1.h),
NVIDIA Image Scaling sharpen-only (NIS_Scaler.h, NIS_SCALER=0), bacondither AdaptiveSharpen.fx (fast_ops=1),
CeeJay LumaSharpen, plain luma unsharp mask."""
import torch
import torch.nn.functional as F
from common import gauss_blur, LUMA


def taps(x, r):
    H, W = x.shape[2], x.shape[3]
    xp = F.pad(x, (r, r, r, r), mode='replicate')
    return lambda dx, dy: xp[:, :, r + dy:r + dy + H, r + dx:r + dx + W]


def luma(x):
    return (x * LUMA).sum(1, keepdim=True)


# ------------------------------------------------------------------ AMD CAS (ReShade CAS.fx form, per-channel)
def cas(x, contrast=0.0, sharpening=1.0):
    t = taps(x, 1)
    a, b, c = t(-1, -1), t(0, -1), t(1, -1)
    d, e, f = t(-1, 0), t(0, 0), t(1, 0)
    g, h, i = t(-1, 1), t(0, 1), t(1, 1)
    mn = torch.min(torch.min(torch.min(d, e), torch.min(f, b)), h)
    mn2 = torch.min(mn, torch.min(torch.min(a, c), torch.min(g, i)))
    mn = mn + mn2
    mx = torch.max(torch.max(torch.max(d, e), torch.max(f, b)), h)
    mx2 = torch.max(mx, torch.max(torch.max(a, c), torch.max(g, i)))
    mx = mx + mx2
    amp = (torch.min(mn, 2.0 - mx) / mx.clamp(min=1e-6)).clamp(0, 1).sqrt()
    peak = -1.0 / (8.0 + (5.0 - 8.0) * contrast)
    w = amp * peak
    out = ((b + d + f + h) * w + e) / (4.0 * w + 1.0)
    return torch.lerp(e, out.clamp(0, 1), sharpening)


# ------------------------------------------------------------------ AMD FSR1 RCAS
def rcas(x, stops=0.2, denoise=False):
    t = taps(x, 1)
    b, d, e, f, h = t(0, -1), t(-1, 0), t(0, 0), t(1, 0), t(0, 1)
    L = lambda p: p[:, 2:3] * 0.5 + (p[:, 0:1] * 0.5 + p[:, 1:2])
    bL, dL, eL, fL, hL = L(b), L(d), L(e), L(f), L(h)
    nz = 0.25 * (bL + dL + fL + hL) - eL
    rng = torch.max(torch.max(torch.max(bL, dL), torch.max(eL, fL)), hL) - torch.min(torch.min(torch.min(bL, dL), torch.min(eL, fL)), hL)
    nz = (nz.abs() / rng.clamp(min=1e-6)).clamp(0, 1)
    nz = -0.5 * nz + 1.0
    mn4 = torch.min(torch.min(b, d), torch.min(f, h))
    mx4 = torch.max(torch.max(b, d), torch.max(f, h))
    hitMin = torch.min(mn4, e) / (4.0 * mx4).clamp(min=1e-6)
    hitMax = (1.0 - torch.max(mx4, e)) / (4.0 * mn4 - 4.0).clamp(max=-1e-6)
    lobeC = torch.max(-hitMin, hitMax)
    lobe = lobeC.max(1, keepdim=True)[0]
    LIMIT = 0.25 - 1.0 / 16.0
    lobe = lobe.clamp(max=0.0).clamp(min=-LIMIT) * (2.0 ** -stops)
    if denoise:
        lobe = lobe * nz
    return ((b + d + f + h) * lobe + e) / (4.0 * lobe + 1.0)


# ------------------------------------------------------------------ NVIDIA NIS sharpen-only (SDR)
def nis(x, sharpness=0.5):
    s = min(max(sharpness, 0.0), 1.0) - 0.5
    MaxScale = 1.25 if s >= 0 else 1.75
    MinScale = 1.25 if s >= 0 else 1.0
    LimitScale = 1.25 if s >= 0 else 1.0
    kDetectRatio, kDetectThres = 2 * 1127.0 / 1024.0, 64.0 / 1024.0
    kMinContrastRatio, kMaxContrastRatio = 2.0, 10.0
    kSharpStartY, kSharpEndY = 0.45, 0.9
    kSharpStrengthMin = max(0.0, 0.4 + s * MinScale * 1.2)
    kSharpStrengthMax = 1.6 + s * MaxScale * 1.8
    kSharpLimitMin = max(0.1, 0.14 + s * LimitScale * 0.32)
    kSharpLimitMax = 0.5 + s * LimitScale * 0.6
    kRatioNorm = 1.0 / (kMaxContrastRatio - kMinContrastRatio)
    kSharpScaleY = 1.0 / (kSharpEndY - kSharpStartY)
    kSharpStrengthScale = kSharpStrengthMax - kSharpStrengthMin
    kSharpLimitScale = kSharpLimitMax - kSharpLimitMin
    kEps = 1.0 / 255.0

    Y = luma(x)
    t = taps(Y, 2)
    p = [[t(j - 2, i - 2) for j in range(5)] for i in range(5)]  # p[row][col]

    def lti(y):
        a_min = torch.min(torch.min(y[0], y[1]), y[2]); a_max = torch.max(torch.max(y[0], y[1]), y[2])
        b_min = torch.min(torch.min(y[2], y[3]), y[4]); b_max = torch.max(torch.max(y[2], y[3]), y[4])
        ac, bc = a_max - a_min, b_max - b_min
        ratio = torch.max(ac, bc) / (torch.min(ac, bc) + kEps)
        return 1.0 - ((ratio - kMinContrastRatio) * kRatioNorm).clamp(0, 1)

    scaleY = 1.0 - ((p[2][2] - kSharpStartY) * kSharpScaleY).clamp(0, 1)
    strength = scaleY * kSharpStrengthScale + kSharpStrengthMin
    limit = (scaleY * kSharpLimitScale + kSharpLimitMin) * p[2][2]

    def usm(px):
        y = -0.6001 * px[1] + 1.2002 * px[2] - 0.6001 * px[3]
        y = y * strength
        y = torch.min(limit, torch.max(-limit, y))
        return y * lti(px)

    u0 = usm([p[i][2] for i in range(5)])
    u90 = usm([p[2][i] for i in range(5)])
    u45 = usm([p[1][1], 0.5 * (p[2][1] + p[1][2]), p[2][2], 0.5 * (p[3][2] + p[2][3]), p[3][3]])
    u135 = usm([p[3][1], 0.5 * (p[3][2] + p[2][1]), p[2][2], 0.5 * (p[2][3] + p[1][2]), p[1][3]])

    q = lambda a, b: p[1 + a][1 + b]
    g0 = (q(0, 0) + q(0, 1) + q(0, 2) - q(2, 0) - q(2, 1) - q(2, 2)).abs()
    g45 = (q(1, 0) + q(0, 0) + q(0, 1) - q(2, 1) - q(2, 2) - q(1, 2)).abs()
    g90 = (q(0, 0) + q(1, 0) + q(2, 0) - q(0, 2) - q(1, 2) - q(2, 2)).abs()
    g135 = (q(1, 0) + q(2, 0) + q(2, 1) - q(0, 1) - q(0, 2) - q(1, 2)).abs()
    g090max, g090min = torch.max(g0, g90), torch.min(g0, g90)
    g45max, g45min = torch.max(g45, g135), torch.min(g45, g135)
    denom = g090max + g45max
    e090 = (g090max / denom.clamp(min=1e-12)).clamp(max=1.0)
    e45 = 1.0 - e090
    c090 = (g090max > g090min * kDetectRatio) & (g090max > kDetectThres) & (g090max > g45min)
    c45 = (g45max > g45min * kDetectRatio) & (g45max > kDetectThres) & (g45max > g090min)
    cg090 = g090max == g0
    cg45 = g45max == g45
    both = c090 & c45
    fe090 = torch.where(both, e090, torch.ones_like(e090))
    fe45 = torch.where(both, e45, torch.ones_like(e45))
    z = torch.zeros_like(e090)
    w0 = torch.where(c090 & cg090, fe090, z)
    w90 = torch.where(c090 & ~cg090, fe090, z)
    w45 = torch.where(c45 & cg45, fe45, z)
    w135 = torch.where(c45 & ~cg45, fe45, z)
    zero = denom == 0
    usmY = u0 * w0 + u90 * w90 + u45 * w45 + u135 * w135
    usmY = torch.where(zero, z, usmY)
    return (x + usmY).clamp(0, 1)


# ------------------------------------------------------------------ bacondither AdaptiveSharpen (fast_ops = 1)
def adaptive_sharpen(x, curve_height=1.0, curveslope=0.5, L_overshoot=0.003, L_compr_low=0.167, L_compr_high=0.334,
                     D_overshoot=0.009, D_compr_low=0.250, D_compr_high=0.500, scale_lim=0.1, scale_cs=0.056, pm_p=0.7):
    sqr = lambda a: a * a
    xs = x.clamp(0, 1)
    t = taps(xs, 2)
    off13 = [(0, 0), (-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1), (0, -2), (-2, 0), (2, 0), (0, 2)]
    c = [t(*o) for o in off13]
    coef = torch.tensor([0.2558, 0.6511, 0.0931], device=x.device).view(1, 3, 1, 1)
    lum = (coef * sqr(c[0])).sum(1, keepdim=True).sqrt()
    blur = (2 * (c[2] + c[4] + c[5] + c[7]) + (c[1] + c[3] + c[6] + c[8]) + 4 * c[0]) / 16
    c_comp = (4.0 / 15.0 + 0.9 * torch.exp2(blur.sum(1, keepdim=True) * (-37.0 / 15.0))).clamp(0, 1)
    bd = lambda k: (blur - c[k]).abs()
    ev = 1.38 * bd(0) + 1.15 * (bd(2) + bd(4) + bd(5) + bd(7)) + 0.92 * (bd(1) + bd(3) + bd(6) + bd(8)) + 0.23 * (bd(9) + bd(10) + bd(11) + bd(12))
    edge = ev.pow(2).sum(1, keepdim=True).sqrt() * c_comp
    T = torch.cat([edge, lum], 1)
    tt = taps(T, 3)
    off25 = off13 + [(0, 3), (1, 2), (-1, 2), (3, 0), (2, 1), (2, -1), (-3, 0), (-2, 1), (-2, -1), (0, -3), (1, -2), (-1, -2)]
    d = [tt(*o) for o in off25]
    E = [di[:, 0:1] for di in d]
    Lm = [di[:, 1:2] for di in d]
    max4 = lambda a, b, c_, d_: torch.max(torch.max(a, b), torch.max(c_, d_))
    maxedge = max4(max4(E[1], E[2], E[3], E[4]), max4(E[5], E[6], E[7], E[8]), max4(E[9], E[10], E[11], E[12]), E[0])
    soft_if = lambda a, b, c_: ((a + b + c_ + 0.056) / (maxedge.abs() + 0.03) - 0.85).clamp(0, 1)
    sbe = (soft_if(E[2], E[9], E[22]) * soft_if(E[7], E[12], E[13]) + soft_if(E[4], E[10], E[19]) * soft_if(E[5], E[11], E[16])
           + soft_if(E[1], E[24], E[21]) * soft_if(E[8], E[14], E[17]) + soft_if(E[3], E[23], E[18]) * soft_if(E[6], E[20], E[15]))
    tcs = (1.091 * sbe - 2.282).clamp(0, 1)
    csx = L_compr_low + (L_compr_high - L_compr_low) * tcs
    csy = D_compr_low + (D_compr_high - D_compr_low) * tcs
    W1 = torch.tensor([0.5, 1.0, 1.41421356237], device=x.device)
    W2 = torch.tensor([0.86602540378, 1.0, 0.54772255751], device=x.device)
    tw = (2.4 * E[0] - 0.82).clamp(0, 1)
    dWx, dWy, dWz = [sqr(W1[k] + (W2[k] - W1[k]) * tw) for k in range(3)]
    l = Lm
    ad = lambda a, b: (a - b).abs()
    mdiff_c0 = 0.02 + 3 * (ad(l[0], l[2]) + ad(l[0], l[4]) + ad(l[0], l[5]) + ad(l[0], l[7])
                           + 0.25 * (ad(l[0], l[1]) + ad(l[0], l[3]) + ad(l[0], l[6]) + ad(l[0], l[8])))

    def mdiff(a, b, c_, d_, e_, f_, g_):
        return (ad(l[g_], l[a]) + ad(l[g_], l[b]) + ad(l[g_], l[c_]) + ad(l[g_], l[d_]) + 0.5 * (ad(l[g_], l[e_]) + ad(l[g_], l[f_])))

    wts = [torch.min(mdiff_c0 / mdiff(24, 21, 2, 4, 9, 10, 1), dWy), dWx,
           torch.min(mdiff_c0 / mdiff(23, 18, 5, 2, 9, 11, 3), dWy), dWx, dWx,
           torch.min(mdiff_c0 / mdiff(4, 20, 15, 7, 10, 12, 6), dWy), dWx,
           torch.min(mdiff_c0 / mdiff(5, 7, 17, 14, 12, 11, 8), dWy),
           torch.min(mdiff_c0 / mdiff(2, 24, 23, 22, 1, 3, 9), dWz),
           torch.min(mdiff_c0 / mdiff(20, 19, 21, 4, 1, 6, 10), dWz),
           torch.min(mdiff_c0 / mdiff(17, 5, 18, 16, 3, 8, 11), dWz),
           torch.min(mdiff_c0 / mdiff(13, 15, 7, 14, 6, 8, 12), dWz)]
    wts = [torch.nan_to_num(w_, nan=0.0, posinf=1e4) for w_ in wts]
    for i0, (ia, ib) in zip((0, 2, 5, 7), ((8, 9), (8, 10), (9, 11), (10, 11))):
        wts[i0] = (torch.max(torch.max((wts[ia] + wts[ib]) / 4, wts[i0]), torch.full_like(wts[i0], 0.25)) + wts[i0]) / 2
    lowthrsum = 0; weightsum = 0; neg_lap = 0
    for pix in range(12):
        lowthr = (13.2 * E[pix + 1] - 0.221).clamp(0.01, 1)
        neg_lap = neg_lap + sqr(l[pix + 1]) * (wts[pix] * lowthr)
        weightsum = weightsum + wts[pix] * lowthr
        lowthrsum = lowthrsum + lowthr / 12
    neg_lap = (neg_lap / weightsum).sqrt()
    sharpen_val = curve_height / (curve_height * curveslope * E[0].abs().pow(3.5) + 0.625)
    sharpdiff = (l[0] - neg_lap) * (lowthrsum * sharpen_val + 0.01)
    allL = torch.cat(l, 1)
    srt = torch.sort(allL, dim=1)[0]
    nmax = (torch.max(srt[:, 23:24], l[0]) * 2 + srt[:, 24:25]) / 3
    nmin = (torch.min(srt[:, 1:2], l[0]) * 2 + srt[:, 0:1]) / 3
    min_dist = torch.min((nmax - l[0]).abs(), (l[0] - nmin).abs())
    pos_scale = min_dist + L_overshoot
    neg_scale = min_dist + D_overshoot
    pos_scale = torch.min(pos_scale, scale_lim * (1 - scale_cs) + pos_scale * scale_cs)
    neg_scale = torch.min(neg_scale, scale_lim * (1 - scale_cs) + neg_scale * scale_cs)

    def soft_lim(v, s_):
        r = v / s_
        return ((r.abs() * (27 + r * r) / (27 + 9 * r * r)).clamp(0, 1)) * s_

    def wpmean(a, b, w_):
        return (w_.abs() * a.abs().pow(pm_p) + (1 - w_).abs() * b.abs().pow(pm_p)).pow(1.0 / pm_p)

    fskip_th = 0.114 * min(abs(L_overshoot), abs(D_overshoot)) ** 0.676 + 3.20e-4
    sd_pos, sd_neg = sharpdiff.clamp(min=0), sharpdiff.clamp(max=0)
    lim = wpmean(sd_pos, soft_lim(sd_pos, pos_scale), csx) - wpmean(sd_neg, soft_lim(sd_neg, neg_scale), csy)
    sharpdiff = torch.where(sharpdiff.abs() > fskip_th, lim, sharpdiff)
    sharpdiff_lim = (l[0] + sharpdiff).clamp(0, 1) - l[0]
    satmul = (l[0] + torch.max(sharpdiff_lim * 0.9, sharpdiff_lim) * 1.03 + 0.03) / (l[0] + 0.03)
    res = l[0] + (sharpdiff_lim * 3 + sharpdiff) / 4 + (xs - l[0]) * satmul
    return res.clamp(0, 1)


# ------------------------------------------------------------------ CeeJay LumaSharpen (pattern 2, default)
def lumasharpen(x, strength=0.65, clamp=0.035):
    t = taps(x, 1)
    blur = (t(-1, -1) + 2 * t(0, -1) + t(1, -1) + 2 * t(-1, 0) + 4 * t(0, 0) + 2 * t(1, 0) + t(-1, 1) + 2 * t(0, 1) + t(1, 1)) / 16
    sharp = x - blur
    sl = (sharp * LUMA * strength * (0.5 / clamp)).sum(1, keepdim=True) + 0.5
    sl = sl.clamp(0, 1) * (clamp * 2.0) - clamp
    return (x + sl).clamp(0, 1)


# ------------------------------------------------------------------ plain luma unsharp mask
def usm(x, amount=0.8, sigma=1.0):
    Y = luma(x)
    return (x + amount * (Y - gauss_blur(Y, sigma))).clamp(0, 1)


BASELINES = {
    'CAS': (cas, 'sharpening', [0.25, 0.5, 0.75, 1.0], dict(contrast=1.0)),
    'CAS_c0': (cas, 'sharpening', [0.25, 0.5, 0.75, 1.0], dict(contrast=0.0)),
    'RCAS': (rcas, 'stops', [1.5, 1.0, 0.6, 0.3, 0.0], dict(denoise=False)),
    'RCAS_dn': (rcas, 'stops', [1.0, 0.5, 0.2, 0.0], dict(denoise=True)),
    'NIS': (nis, 'sharpness', [0.0, 0.25, 0.5, 0.75, 1.0], {}),
    'AdaptiveSharpen': (adaptive_sharpen, 'curve_height', [0.3, 0.6, 1.0, 1.5, 2.0], {}),
    'LumaSharpen': (lumasharpen, 'strength', [0.3, 0.65, 1.0, 1.5, 2.5], {}),
    'USM': (usm, 'amount', [0.3, 0.6, 1.0, 1.5, 2.0], {}),
}
