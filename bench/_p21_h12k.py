"""P21 H12k screening: scRGB perceptual luma r / (k + r), r = sqrt(Y) (P17-P21: k = 1, knee at 80 nits); k moves the knee
to 80 k^2 nits and keeps the square-root shape below it. Patches candidate_ref (perceptual_luma, apply for space 2),
k from env P21_K. Importing patches; as a script runs the given script's __main__. usage: python _p21_h12k.py script.py args..."""
import os, runpy, sys
import torch
import candidate_ref as cr

K = float(os.environ.get("P21_K", "1"))
_pl, _apply = cr.perceptual_luma, cr.apply


def perceptual_luma(rgb, space):
    if space != 2: return _pl(rgb, space)
    r = cr.dot_luma(cr.sanitize(rgb, space), cr.REC709).clamp_min(0).sqrt()
    return r / (K + r)


def apply(rgb, luma, delta, confidence, space=1, debug=0):
    if space != 2 or debug: return _apply(rgb, luma, delta, confidence, space, debug)
    rgb = cr.sanitize(rgb, space)
    target = (luma + delta).clamp(0, 0.996105)
    r0 = K * luma / (1 - luma).clamp_min(0.003895); r1 = K * target / (1 - target)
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
