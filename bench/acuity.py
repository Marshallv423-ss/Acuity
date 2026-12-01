"""Torch reference of the Acuity sharpener (research/parametric form, differentiable)."""
import torch
import torch.nn.functional as F
from common import LUMA


def taps(x, r):
    H, W = x.shape[2], x.shape[3]
    xp = F.pad(x, (r, r, r, r), mode='replicate')
    return lambda dx, dy: xp[:, :, r + dy:r + dy + H, r + dx:r + dx + W]


def acuity(x, p, far=True, limiter=True, soft_p=4.0, rng_far=False, per_channel=False, linear=False):
    """p: dict of tensors/floats. x: (N,3,H,W) sRGB-encoded."""
    src = x.clamp(0, 1) ** 2.2 if linear else x
    Y = src if per_channel else (src * LUMA).sum(1, keepdim=True)
    t = taps(Y, 2 if far else 1)
    c = t(0, 0)
    n, s, e, w = t(0, -1), t(0, 1), t(1, 0), t(-1, 0)
    ne, nw, se, sw = t(1, -1), t(-1, -1), t(1, 1), t(-1, 1)
    cross = n + s + e + w
    diag = ne + nw + se + sw
    nb = [n, s, e, w, ne, nw, se, sw, c]
    mn, mx = nb[0], nb[0]
    for v in nb[1:]:
        mn, mx = torch.min(mn, v), torch.max(mx, v)
    R = mx - mn
    q = (c - 0.25 * cross).abs() / (R + 1e-4)
    if 'al' in p:  # exempt line-like (anisotropic Hessian) structure from the Nyquist suppression
        Lxx, Lyy = w + e - 2 * c, n + s - 2 * c
        Lxy = 0.25 * (se + nw - ne - sw)
        m = 0.5 * (Lxx + Lyy).abs()
        r = torch.sqrt((0.5 * (Lxx - Lyy)) ** 2 + Lxy ** 2 + 1e-12)
        aniso = torch.min(m, r) / (torch.max(m, r) + 1e-5)
        q = q * (1.0 - p['al'] * aniso)
    gq = 1.0 - p['qc'] * torch.clamp(q / p['q0'], 0, 1)
    if p.get('qA_only', False):  # suppress only the Nyquist-peaked cross-Laplacian term
        D = gq * p['A'] * (c - 0.25 * cross) + p['B'] * (c - 0.25 * diag)
        gain = 1.0
    else:
        D = p['A'] * (c - 0.25 * cross) + p['B'] * (c - 0.25 * diag)
        gain = gq
    if far:
        f4 = [t(0, -2), t(0, 2), t(2, 0), t(-2, 0)]
        D = D + p['Fr'] * (c - 0.25 * sum(f4))
    if 'beta' in p:  # directional: drop the along-edge (tangential) curvature of the cross-Laplacian term on coherent edges
        gx = 0.25 * ((ne + 2 * e + se) - (nw + 2 * w + sw))
        gy = 0.25 * ((sw + 2 * s + se) - (nw + 2 * n + ne))
        g2 = gx * gx + gy * gy + 1e-10
        Dxx, Dyy = w + e - 2 * c, n + s - 2 * c
        Dxy = 0.25 * (se + nw - ne - sw)
        Dtt = (gy * gy * Dxx - 2 * gx * gy * Dxy + gx * gx * Dyy) / g2
        wdir = torch.clamp(g2 / (R * R + 1e-8), 0, 1)
        D = D + p['beta'] * wdir * (0.25 * p['A']) * Dtt
    if 'k' in p:
        gain = gain / (1.0 + (R / p['k']) ** 2)
    if 'tau' in p:
        gain = gain * (R * R / (R * R + p['tau'] ** 2))
    if 'gt' in p:  # Sobel-gradient gate (noise-robust structure detector)
        gx = 0.25 * ((ne + 2 * e + se) - (nw + 2 * w + sw))
        gy = 0.25 * ((sw + 2 * s + se) - (nw + 2 * n + ne))
        g2 = gx * gx + gy * gy
        gain = gain * (g2 + p['gfl'] * p['gt'] ** 2) / (g2 + p['gt'] ** 2)
    d = gain * D
    if limiter:
        up = (mx - c) + p['ov_rel'] * R + 1e-4
        dn = (c - mn) + p['ov_rel'] * R + 1e-4
        h = torch.where(d > 0, up, dn)
        if soft_p == float('inf'):
            d = torch.max(torch.min(d, up), -dn)
        else:
            r = d / h
            d = d / (1.0 + r.abs() ** soft_p) ** (1.0 / soft_p)
    if linear:
        Yl = (src * LUMA).sum(1, keepdim=True) if not per_channel else src
        newY = (Yl + d).clamp(min=0)
        if per_channel:
            return (newY ** (1 / 2.2)).clamp(0, 1)
        ratio = newY / Yl.clamp(min=1e-5)
        return ((src * ratio).clamp(0, 1)) ** (1 / 2.2)
    return (x + d).clamp(0, 1)
