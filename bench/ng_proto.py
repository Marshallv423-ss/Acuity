"""Next-generation (NG) research prototypes, 2026-12-02. Offline torch only; nothing here ships.
All candidates act on perceptual luma and apply the correction as P15 does (additive luma shift limited to the RGB cube).

Families
  NG-A  multiscale band-pass: D_fine = I - B1, D_mid = B1 - B2 (Gaussian or binomial low-passes), gains (g_fine, g_mid)
  NG-B  directional: structure-tensor orientation; 1-D band along the edge normal (+ optional tangent smoothing),
        blended with the isotropic band by coherence
  NG-C  regularized inverse: R = H*/(|H|^2 + lambda) for a Gaussian blur H of sigma s, as a compact D4 kernel
  NG-E  learned: least-squares D4-symmetric correction kernels fitted on training data (global, or hashed by
        orientation x coherence x strength as in RAISR-style filter banks)
Each can run free-standing (x + a * corr, optional 3x3 range limit) or inside P15's machinery via
candidate_ref.BAND_HP (regional gate, noise support, Nyquist protection, smooth range limiter unchanged)."""
import math
import numpy as np, torch
import torch.nn.functional as F
import candidate_ref as cr
from candidate_ref import Controls, spatial
from methods import taps

SHIP_BAND = (4.0, 3.0, 0.2)  # P15 band (constant: _p9_pareto sets cr.BAND = None on import)


def ylum(x):
    return cr.perceptual_luma(x[:, :3], 1)


def gblur(y, s):
    r = max(1, int(math.ceil(3 * s)))
    t = torch.arange(-r, r + 1, device=y.device, dtype=y.dtype)
    k = torch.exp(-t * t / (2 * s * s)); k = k / k.sum()
    y = F.conv2d(F.pad(y, (r, r, 0, 0), mode="replicate"), k.view(1, 1, 1, -1))
    return F.conv2d(F.pad(y, (0, 0, r, r), mode="replicate"), k.view(1, 1, -1, 1))


def conv(y, K):
    K = torch.as_tensor(K, device=y.device, dtype=y.dtype)
    r = K.shape[0] // 2
    return F.conv2d(F.pad(y, (r, r, r, r), mode="replicate"), K.view(1, 1, *K.shape))


def binom3(y):
    return conv(y, np.outer([.25, .5, .25], [.25, .5, .25]))


def q5(y, q=0.2):
    b = np.array([q / 2, q / 2, 1 - 2 * q, q / 2, q / 2]); return conv(y, np.outer(b, b))


def lowpass(y, spec):
    """spec: ('g', sigma) Gaussian, 'b3' binomial 3x3, ('q', q) P15's 5x5 q kernel."""
    if spec == "b3": return binom3(y)
    kind, v = spec
    return gblur(y, v) if kind == "g" else q5(y, v)


def multiscale(b1, b2, fine):
    """NG-A high-pass replacement: (B1 - B2) + fine * (I - B1). fine = 0 is a pure band-pass (zero at DC)."""
    def hp(y):
        l1 = lowpass(y, b1)
        return (l1 - lowpass(y, b2)) + fine * (y - l1)
    return hp


# ---------------------------------------------------------------- NG-B directional
def structure(y, rho=1.0):
    """Orientation (unit normal nx, ny) and coherence from the Gaussian(rho)-smoothed structure tensor of Sobel gradients."""
    t = taps(y, 1)
    gx = (t(1, -1) - t(-1, -1)) + 2 * (t(1, 0) - t(-1, 0)) + (t(1, 1) - t(-1, 1))
    gy = (t(-1, 1) - t(-1, -1)) + 2 * (t(0, 1) - t(0, -1)) + (t(1, 1) - t(1, -1))
    jxx, jyy, jxy = gblur(gx * gx, rho), gblur(gy * gy, rho), gblur(gx * gy, rho)
    tr = jxx + jyy
    d = ((jxx - jyy).square() + 4 * jxy.square()).sqrt()
    coh = (d / (tr + 1e-10)).square()  # ((l1 - l2) / (l1 + l2))^2
    th = 0.5 * torch.atan2(2 * jxy, jxx - jyy)  # dominant gradient direction = edge normal
    return th.cos(), th.sin(), coh


def sample(y, ox, oy):
    """Bilinear sample of y at p + (ox, oy) (pixel units; per-pixel offset maps), replicate borders."""
    n, _, h, w = y.shape
    gx = torch.arange(w, device=y.device, dtype=y.dtype).view(1, 1, w) + ox[:, 0]
    gy = torch.arange(h, device=y.device, dtype=y.dtype).view(1, h, 1) + oy[:, 0]
    grid = torch.stack((2 * (gx + 0.5) / w - 1, 2 * (gy + 0.5) / h - 1), -1)
    return F.grid_sample(y, grid, mode="bilinear", padding_mode="border", align_corners=False)


def directional(q=0.2, tangent=0.0, rho=1.0, power=1.0, iso=None):
    """NG-B: 1-D P15 band profile [q/2, q/2, 1-2q, q/2, q/2] along the edge normal; tangent > 0 also averages
    [t, 1-2t, t] along the tangent at +-1 px. Blended with the isotropic band (iso, default P15's) by coherence^power."""
    w1 = (q / 2, q / 2, 1 - 2 * q, q / 2, q / 2)
    def hp(y):
        nx, ny, coh = structure(y, rho)
        lp = 0
        tw = (tangent, 1 - 2 * tangent, tangent) if tangent else (0, 1, 0)
        for a, wa in zip((-2, -1, 0, 1, 2), w1):
            for b, wb in zip((-1, 0, 1), tw):
                if wb == 0: continue
                ox, oy = a * nx - b * ny, a * ny + b * nx
                lp = lp + wa * wb * sample(y, ox, oy)
        d = y - lp
        i = (iso or (lambda z: cr.band_highpass(z, 0.2)))(y)
        c = coh ** power
        return c * d + (1 - c) * i
    return hp


# ---------------------------------------------------------------- NG-C / NG-E kernels
def d4_orbits(r):
    """Offsets of a (2r+1)^2 window grouped into D4 orbits, excluding the centre."""
    seen, orbits = set(), []
    for j in range(0, r + 1):
        for i in range(j, r + 1):
            if i == 0 and j == 0: continue
            o = sorted({(sx * a, sy * b) for a, b in ((i, j), (j, i)) for sx in (1, -1) for sy in (1, -1)})
            orbits.append(o)
    return orbits


def orbit_features(y, orbits, r):
    t = taps(y, r); c = t(0, 0)
    return torch.cat([sum(t(dx, dy) - c for dx, dy in o) for o in orbits], 1)  # DC-free by construction


def kernel_from(w, orbits, r):
    K = np.zeros((2 * r + 1, 2 * r + 1))
    for wk, o in zip(w, orbits):
        for dx, dy in o:
            K[r + dy, r + dx] += wk; K[r, r] -= wk
    return K


def wiener_kernel(sigma, lam, r=3):
    """NG-C: correction kernel (R - 1) for R = H/(H^2 + lam), H a Gaussian blur of sigma, least-squares projected onto
    the D4 orbits of a (2r+1)^2 window over the full frequency plane."""
    orbits = d4_orbits(r)
    f = np.fft.fftfreq(64); FX, FY = np.meshgrid(f, f)
    H = np.exp(-2 * (np.pi * sigma) ** 2 * (FX ** 2 + FY ** 2))
    T = H / (H * H + lam) - 1
    A = np.stack([sum(np.cos(2 * np.pi * (FX * dx + FY * dy)) - 1 for dx, dy in o).ravel() for o in orbits], 1)
    w = np.linalg.lstsq(A, T.ravel(), rcond=None)[0]
    return kernel_from(w, orbits, r)


class LSFit:
    """NG-E: accumulates normal equations for residual(ref - in) ~ sum_k w_k * orbit feature_k, optionally per hash bucket."""
    def __init__(self, r=3, buckets=1, sym="d4"):
        self.r, self.buckets, self.sym = r, buckets, sym
        self.orbits = d4_orbits(r) if sym == "d4" else point_orbits(r)
        k = len(self.orbits)
        self.A = torch.zeros(buckets, k, k, dtype=torch.float64); self.b = torch.zeros(buckets, k, dtype=torch.float64)

    def add(self, x, ref, hasher=None):
        y, yr = ylum(x), ylum(ref)
        Fm = orbit_features(y, self.orbits, self.r)
        m = self.r + 2
        Fm, res = Fm[..., m:-m, m:-m], (yr - y)[..., m:-m, m:-m]
        Fv = Fm.permute(0, 2, 3, 1).reshape(-1, Fm.shape[1]).double(); rv = res.reshape(-1).double()
        if self.buckets == 1:
            self.A[0] += (Fv.T @ Fv).cpu(); self.b[0] += (Fv.T @ rv).cpu()
        else:
            idx = hasher(y)[..., m:-m, m:-m].reshape(-1)
            for k in range(self.buckets):
                s = idx == k
                if s.any():
                    self.A[k] += (Fv[s].T @ Fv[s]).cpu(); self.b[k] += (Fv[s].T @ rv[s]).cpu()

    def solve(self, ridge=1e-6):
        k = self.A.shape[1]
        I = torch.eye(k, dtype=torch.float64)
        sc = torch.diagonal(self.A, dim1=1, dim2=2).mean(1).clamp_min(1e-12)
        return torch.linalg.solve(self.A + ridge * sc[:, None, None] * I, self.b[..., None])[..., 0].numpy()


def point_orbits(r):
    """Centrosymmetric pairs {o, -o} of a (2r+1)^2 window (for orientation-specific hashed filters)."""
    out, seen = [], set()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if (dx, dy) == (0, 0) or (dx, dy) in seen: continue
            seen |= {(dx, dy), (-dx, -dy)}; out.append([(dx, dy), (-dx, -dy)])
    return out


def raisr_hash(n_angle=8, coh_edges=(0.25, 0.5), str_edges=(0.002, 0.01), rho=1.0):
    def h(y):
        nx, ny, coh = structure(y, rho)
        t = taps(y, 1)
        gx = 0.5 * (t(1, 0) - t(-1, 0)); gy = 0.5 * (t(0, 1) - t(0, -1))
        st = gblur((gx * gx + gy * gy), rho).sqrt()
        ang = torch.atan2(ny, nx) % math.pi
        a = (ang / math.pi * n_angle).long().clamp(0, n_angle - 1)
        c = torch.bucketize(coh, torch.tensor(coh_edges, device=y.device, dtype=y.dtype))
        s = torch.bucketize(st, torch.tensor(str_edges, device=y.device, dtype=y.dtype))
        nc, ns = len(coh_edges) + 1, len(str_edges) + 1
        return ((a * nc + c) * ns + s)[:, 0]
    h.buckets = n_angle * (len(coh_edges) + 1) * (len(str_edges) + 1)
    return h


def corr_linear(w, orbits, r):
    def hp(y):
        return (orbit_features(y, orbits, r) * torch.as_tensor(w, device=y.device, dtype=y.dtype).view(1, -1, 1, 1)).sum(1, keepdim=True)
    return hp  # the fitted correction itself (positive mid-band response = sharpening)


def corr_hashed(W, orbits, r, hasher):
    def hp(y):
        Fm = orbit_features(y, orbits, r)
        idx = hasher(y)
        Wt = torch.as_tensor(W, device=y.device, dtype=y.dtype)  # (buckets, k)
        w = Wt[idx].permute(0, 3, 1, 2)  # (n, k, h, w)
        return (Fm * w).sum(1, keepdim=True)
    return hp


# ---------------------------------------------------------------- application
def apply_luma(x, delta):
    rgb = x[:, :3]
    d = torch.minimum(torch.maximum(delta, -rgb.amin(1, keepdim=True)), 1 - rgb.amax(1, keepdim=True))
    return (rgb + d).clamp(0, 1)


def range3(y, d):
    p = F.pad(y, (1, 1, 1, 1), mode="replicate"); h, w = y.shape[-2:]
    nb = torch.stack([p[:, :, 1 + dy:1 + dy + h, 1 + dx:1 + dx + w] for dy in (-1, 0, 1) for dx in (-1, 0, 1)], 0)
    return torch.minimum(torch.maximum(d, nb.amin(0) - y), nb.amax(0) - y)


def free(hp, a, limit=False):
    """Free-standing: x + a * hp(y) as a luma shift; limit=True clips to the 3x3 range."""
    def f(x):
        y = ylum(x); d = a * hp(y)
        if limit: d = range3(y, d)
        return apply_luma(x, d)
    return f


def in_p15(hp, S, fast=False, scale=1.0):
    """Inside P15: hp replaces the band high-pass (gate, support, Nyquist protection, limiter unchanged)."""
    def f(x):
        cr.BAND, cr.BAND_HP = SHIP_BAND, (lambda y: scale * hp(y))
        try: return spatial(x, Controls(strength=S), fast)
        finally: cr.BAND_HP = None
    return f


def p15(S, fast=False):
    def f(x):
        cr.BAND = SHIP_BAND
        return spatial(x, Controls(strength=S), fast)
    return f
