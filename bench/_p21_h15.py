"""P21 H15 screening (log tail, see below; derived from _p21_h14.py). H14 docstring follows. P21 H14 screening: scRGB working luma = the shipped sqrt(Y)/(1+sqrt(Y)) up to 80 nits (bit-exact), a PQ-shaped tail
above: 0.5 + k (PQ(nits) - PQ(80)), k = 0.5 / (1 - PQ(80)) (1.0 at 10000 nits; continues past it). Patches
candidate_ref (perceptual_luma, apply for space 2). Importing patches. usage: python _p21_h14.py script.py args..."""
import runpy, sys
import torch
import candidate_ref as cr

M1, M2, C1, C2, C3 = 0.1593017578125, 78.84375, 0.8359375, 18.8515625, 18.6875
pq = lambda n: ((C1 + C2 * (n / 1e4) ** M1) / (1 + C3 * (n / 1e4) ** M1)) ** M2
def ipq(v):
    p = v.clamp_min(0) ** (1 / M2)
    return 1e4 * ((p - C1).clamp_min(0) / (C2 - C3 * p)) ** (1 / M1)
import os
PQ80 = pq(torch.tensor(80.0, dtype=torch.float64)).item()
K = float(os.environ.get("P21_H14K", 0.5 / (1 - PQ80)))  # 1.265 = C1 join at 80 nits (working luma > 1 above ~3000 nits)
import math
CAP = 0.5 + 0.125 * math.log(65504.0)
_pl, _apply = cr.perceptual_luma, cr.apply


def fwd(Y):  # Y in 80-nit units; H15: 0.5 + ln(Y) / 8 above 80 nits (C1)
    r = Y.clamp_min(0).sqrt()
    return torch.where(Y <= 1, r / (1 + r), 0.5 + 0.125 * Y.clamp_min(1).log())


def inv_root(c):  # sqrt(Y) for working luma c
    low = c / (1 - c.clamp(max=0.5))
    high = torch.exp(4 * (c.clamp_min(0.5) - 0.5))  # sqrt(exp(8 (c - 0.5)))
    return torch.where(c <= 0.5, low, high)


def perceptual_luma(rgb, space):
    if space != 2: return _pl(rgb, space)
    return fwd(cr.dot_luma(cr.sanitize(rgb, space), cr.REC709))


def apply(rgb, luma, delta, confidence, space=1, debug=0):
    if space != 2 or debug: return _apply(rgb, luma, delta, confidence, space, debug)
    rgb = cr.sanitize(rgb, space)
    target = (luma + delta).clamp(0, CAP)
    r0 = inv_root(luma); r1 = inv_root(target)
    limit = 0.6 * r0.square() + 0.018
    shift = ((r1 - r0) * (r1 + r0)).clamp(-limit, limit)
    lum = r0.square()
    gain = torch.where(lum > 0, ((lum + shift) / lum.clamp_min(1e-30)).clamp(0, 2), torch.ones_like(lum))
    out = (rgb * gain + (lum + shift - gain * lum).clamp_min(0)).clamp(-65504, 65504)
    return torch.where(delta.abs() < 1e-8, rgb, out)


cr.perceptual_luma, cr.apply = perceptual_luma, apply

if __name__ == "__main__":
    sys.argv = sys.argv[1:]
    runpy.run_path(sys.argv[0], run_name="__main__")
