"""Phase 9 prototypes (torch, SDR). H13 band-shaped restoration:
  u = a * (y - G_sigma y)  (mid-band residual on perceptual luma; optional fine term b * Laplacian3x3)
  limit: existing strict extrema (centre above/below both neighbours on an axis or diagonal) may grow by kappa*|u|;
  every other pixel stays within the 3x3 range (+ margin*span), so edges get no new extrema (no halo).
  soft limiter as Acuity: delta = u / (1 + (u/M)^4)^(1/4). Optional regional noise floor support (P8 Block/Cell)."""
import torch, torch.nn.functional as F
import candidate_ref as cr

def gauss(x, s):
    r = max(1, int(3 * s + 0.5)); t = torch.arange(-r, r + 1, device=x.device, dtype=x.dtype)
    k = torch.exp(-t * t / (2 * s * s)); k = k / k.sum()
    x = F.conv2d(F.pad(x, (r, r, 0, 0), mode="replicate"), k.view(1, 1, 1, -1))
    return F.conv2d(F.pad(x, (0, 0, r, r), mode="replicate"), k.view(1, 1, -1, 1))

def bil9(x, q):
    """Shader-feasible blur: 3x3 grid of bilinear fetches at offsets {-1.5, 0, 1.5} with weights (q, 1-2q, q) per axis
    == separable 5-tap kernel [q/2, q/2, 1-2q, q/2, q/2] (variance 5q)."""
    k = torch.tensor([q / 2, q / 2, 1 - 2 * q, q / 2, q / 2], device=x.device, dtype=x.dtype)
    x = F.conv2d(F.pad(x, (2, 2, 0, 0), mode="replicate"), k.view(1, 1, 1, -1))
    return F.conv2d(F.pad(x, (0, 0, 2, 2), mode="replicate"), k.view(1, 1, -1, 1))

def band(x, a=0.5, sigma=1.2, kappa=0.0, b=0.0, margin=0.0, noise=True, gate_sharp=0.3, out_delta=False, q=None):
    rgb = x[:, :3]
    y = cr.perceptual_luma(rgb, 1)
    u = a * (y - (bil9(y, q) if q is not None else gauss(y, sigma)))
    p = F.pad(y, (1, 1, 1, 1), mode="replicate")
    H, W = y.shape[-2:]
    t = lambda dx, dy: p[:, :, 1 + dy:1 + dy + H, 1 + dx:1 + dx + W]
    n, s, w, e = t(0, -1), t(0, 1), t(-1, 0), t(1, 0)
    nw, ne, sw, se = t(-1, -1), t(1, -1), t(-1, 1), t(1, 1)
    if b:
        u = u + b * (y - 0.25 * (n + s + w + e))
    stack = torch.cat([y, n, s, w, e, nw, ne, sw, se], 1)
    lo, hi = stack.amin(1, keepdim=True), stack.amax(1, keepdim=True)
    span = hi - lo
    if noise:  # P8 regional noise floor as grain support (same estimator, same threshold rule)
        _, nf = cr.regional(rgb, 1)
        edge = 0.25 * ((e - w).abs() + (s - n).abs())
        u = u * (edge.square() + 1e-12) / (edge.square() + nf.square() + 1e-12)
    up = torch.maximum(torch.maximum(y - torch.maximum(w, e), y - torch.maximum(n, s)), torch.maximum(y - torch.maximum(nw, se), y - torch.maximum(ne, sw)))
    dn = torch.maximum(torch.maximum(torch.minimum(w, e) - y, torch.minimum(n, s) - y), torch.maximum(torch.minimum(nw, se) - y, torch.minimum(ne, sw) - y))
    sc = 1.0 / (gate_sharp * span + 1e-6)
    allow = kappa * u.abs()
    upper = (hi - y) + margin * span + allow * (up * sc).clamp(0, 1) + 1e-6
    lower = (y - lo) + margin * span + allow * (dn * sc).clamp(0, 1) + 1e-6
    nrm = (u / torch.where(u >= 0, upper, lower)) ** 4
    delta = u * (1 + nrm).pow(-0.25)
    if out_delta: return delta
    out = (rgb + torch.minimum(torch.maximum(delta, -rgb.amin(1, keepdim=True)), 1 - rgb.amax(1, keepdim=True))).clamp(0, 1)
    return torch.cat((out, x[:, 3:]), 1)

# ---- H14: two-band hybrid = P8 pixel-scale amount (exact mirror) + mid-band residual, one limiter ----
import inspect
_src = inspect.getsource(cr.analyze).replace("    return c, delta, confidence, span", "    CAP.update(locals())\n    return c, delta, confidence, span")
_ns = dict(vars(cr)); _ns["CAP"] = CAP = {}; _ns["BAND"] = None  # prototypes add their own band term to the P8 amount
exec(_src, _ns)
_analyze = _ns["analyze"]

def hybrid(x, s=0.8, a=0.5, sigma=1.2, fast=False, stability=0.73, band_limit="p8"):
    from candidate_ref import Controls
    rgb = x[:, :3]
    CAP.clear()
    _analyze(rgb, Controls(strength=s, stability=stability), fast, 1)
    L = CAP
    y = L["y"]; amount = L["amount"]
    ub = a * (y - gauss(y, sigma))
    sup = L["support"] if torch.is_tensor(L["support"]) else 1.0
    if not torch.is_tensor(L["support"]) or True:
        # same grain support as P8 (noise floor); P8's support already includes the sparse term for Fast
        _, nf = cr.regional(rgb, 1)
        n, s_, w, e = L["n"], L["s"], L["w"], L["e"]
        edge = 0.25 * ((e - w).abs() + (s_ - n).abs())
        ub = ub * (edge.square() + 1e-12) / (edge.square() + nf.square() + 1e-12)
    u = amount + ub
    upper, lower = L["upper"], L["lower"]
    if lim_margin or range5:  # H16: extra room for the band share of the correction
        if range5:
            p5 = F.pad(y, (2, 2, 2, 2), mode="replicate")
            win = F.unfold(p5, 5).view(y.shape[0], 25, *y.shape[-2:])
            hi5, lo5 = win.amax(1, keepdim=True), win.amin(1, keepdim=True)
            upper = torch.maximum(upper, w * upper + (1 - w) * (hi5 - y + 1e-6))
            lower = torch.maximum(lower, w * lower + (1 - w) * (y - lo5 + 1e-6))
        if lim_margin:
            span = L["span"]
            upper = upper + (1 - w) * lim_margin * span
            lower = lower + (1 - w) * lim_margin * span
    nrm = (u / torch.where(u >= 0, upper, lower)) ** 4
    delta = u * (1 + nrm).pow(-0.25)
    out = (rgb + torch.minimum(torch.maximum(delta, -rgb.amin(1, keepdim=True)), 1 - rgb.amax(1, keepdim=True))).clamp(0, 1)
    return torch.cat((out, x[:, 3:]), 1)

def adapt(x, s=0.8, a=1.0, q=0.2, mode="add", stability=0.73, m0=0.5, tau=0.5, nfm=1.0, grain=False, beta=0.0, lim_margin=0.0, range5=False, rho=0.0):
    """H15: band term everywhere + P8 pixel-scale amount weighted by regional softness w = saturate(2m - 1).
    mode 'add': u = a*ub + w*amount ; 'switch': u = (1-w)*a*ub + w*amount. P8 limiter (range + gated peak allowance)."""
    from candidate_ref import Controls
    rgb = x[:, :3]
    CAP.clear()
    _analyze(rgb, Controls(strength=s, stability=stability), False, 1)
    L = CAP
    y = L["y"]; amount = L["amount"]
    m, nf = cr.regional(rgb, 1)
    w = ((m - m0) / tau).clamp(0, 1)
    n, s_, ww, e = L["n"], L["s"], L["w"], L["e"]
    edge = 0.25 * ((e - ww).abs() + (s_ - n).abs())
    thr2 = (nfm * nf).square() + (L["threshold2"] - nf.square() if grain else 0)
    a = a * (1 - rho * stability * L["nyquist"]) if rho else a  # H19: Stability acts on the band via the P8 Nyquist cue
    ub = a * (y - bil9(y, q)) * (edge.square() + 1e-12) / (edge.square() + thr2 + 1e-12)
    u = ub + w * amount if mode == "add" else (1 - w) * (ub + beta * amount) + w * amount  # H18: beta keeps part of the pixel term
    upper, lower = L["upper"], L["lower"]
    if lim_margin or range5:  # H16: extra room for the band share of the correction
        if range5:
            p5 = F.pad(y, (2, 2, 2, 2), mode="replicate")
            win = F.unfold(p5, 5).view(y.shape[0], 25, *y.shape[-2:])
            hi5, lo5 = win.amax(1, keepdim=True), win.amin(1, keepdim=True)
            upper = torch.maximum(upper, w * upper + (1 - w) * (hi5 - y + 1e-6))
            lower = torch.maximum(lower, w * lower + (1 - w) * (y - lo5 + 1e-6))
        if lim_margin:
            span = L["span"]
            upper = upper + (1 - w) * lim_margin * span
            lower = lower + (1 - w) * lim_margin * span
    nrm = (u / torch.where(u >= 0, upper, lower)) ** 4
    delta = u * (1 + nrm).pow(-0.25)
    out = (rgb + torch.minimum(torch.maximum(delta, -rgb.amin(1, keepdim=True)), 1 - rgb.amax(1, keepdim=True))).clamp(0, 1)
    return torch.cat((out, x[:, 3:]), 1)

def p9(x, S=0.8, k=1.875, q=0.2, m0=0.5, tau=0.5, nfm=1.0, grain=False, beta=0.0, lim_margin=0.0, range5=False, rho=0.0, stability=0.73):
    """P9 candidate: switch form, band gain a = k*S, P8 pixel-scale term at strength S where the region reads soft."""
    return adapt(x, S, k * S, q, "switch", stability=stability, m0=m0, tau=tau, nfm=nfm, grain=grain, beta=beta, lim_margin=lim_margin, range5=range5, rho=rho)


def lite9(x, S=0.8, K=4.0, gate=True, stability=0.73, nfm=3.0, kern="sep"):
    """H17: Lite + band term. Lite's 5-tap amount and limiter; band = K*S*(1 - P'*nyq_lite)*(y - bil9(y)) with 3*nf
    grain support. gate=True blends by the regional softness w (needs the third stats pass); False uses the band only."""
    from candidate_ref import Controls, perceptual_luma, taps, effective, EPS
    rgb = x[:, :3]
    ctl = Controls(strength=S, stability=stability)
    y = perceptual_luma(rgb, 1)
    t = taps(y, 1)
    c, n, s, w, e = t(0, 0), t(0, -1), t(0, 1), t(-1, 0), t(1, 0)
    lap = c - 0.25 * ((n + s) + (w + e))
    row = torch.cat([n, s, w, e, c], 1)
    lo, hi = row.amin(1, keepdim=True), row.amax(1, keepdim=True)
    span = hi - lo
    strength, stab, grain_adjust, margin_adjust = effective(ctl)
    p = min(max(stab + 0.17, 0.0), 1.0)
    nyq = (lap.abs() / (span + EPS) * (1.0 / 0.22)).clamp(0, 1)
    m, nf = cr.regional(rgb, 1)
    edge = 0.25 * ((e - w).abs() + (s - n).abs())
    sup = lambda t2: (edge.square() + 1e-12) / (edge.square() + t2 + 1e-12)
    pix = 3.75 * strength * (1 - p * nyq) * sup(grain_adjust ** 2 + nf.square()) * lap
    if kern == "quad4":  # H17c: cross taps + four bilinear 2x2 off-axis quadrants (4 fetches); centre .216, axis .12, off .019
        t2 = taps(y, 2)
        off = sum(t2(dx, dy) for dx in (-2, -1, 1, 2) for dy in (-2, -1, 1, 2))
        hp = y - (0.216 * y + 0.12 * ((n + s) + (w + e)) + 0.019 * off)
    else:
        hp = y - bil9(y, 0.2)
    band = K * strength * (1 - p * nyq) * sup(grain_adjust ** 2 + (nfm * nf).square()) * hp
    if gate:
        wgt = ((m - 0.5) / 0.5).clamp(0, 1)
        delta = wgt * pix + (1 - wgt) * band
    else:
        delta = band
    extra = (0.015 + margin_adjust) * span
    limit = torch.where(delta > 0, hi - c, c - lo) + extra + EPS
    delta = delta * torch.rsqrt((1 + (delta / limit).square().square()).sqrt())
    out = (rgb + torch.minimum(torch.maximum(delta, -rgb.amin(1, keepdim=True)), 1 - rgb.amax(1, keepdim=True))).clamp(0, 1)
    return torch.cat((out, x[:, 3:]), 1)
