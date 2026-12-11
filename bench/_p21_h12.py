"""P21 H12 screening: scRGB perceptual luma as PQ of the luminance (80 nits per unit), as HDR10 uses, instead of
sqrt(Y) / (1 + sqrt(Y)). Patches candidate_ref (perceptual_luma and apply for space 2; P19's luminance-gain apply and
+-(0.6 Y + 0.018) bound kept), then runs the given script's __main__. usage: python _p21_h12.py script.py args..."""
import runpy, sys
import torch
import candidate_ref as cr

_pl, _apply = cr.perceptual_luma, cr.apply


def perceptual_luma(rgb, space):
    if space != 2: return _pl(rgb, space)
    y = cr.dot_luma(cr.sanitize(rgb, space), cr.REC709).clamp_min(0)
    return cr.encode_hdr((y * (80 / 10000)).clamp(0, 1), 3)


def apply(rgb, luma, delta, confidence, space=1, debug=0):
    if space != 2 or debug: return _apply(rgb, luma, delta, confidence, space, debug)
    rgb = cr.sanitize(rgb, space)
    y0 = cr.decode_hdr(luma, 3) * 125.0
    y1 = cr.decode_hdr((luma + delta).clamp(0, 1), 3) * 125.0
    limit = 0.6 * y0 + 0.018
    shift = (y1 - y0).clamp(-limit, limit)
    gain = torch.where(y0 > 0, ((y0 + shift) / y0.clamp_min(1e-30)).clamp(0, 2), torch.ones_like(y0))
    out = (rgb * gain + (y0 + shift - gain * y0).clamp_min(0)).clamp(-65504, 65504)
    return torch.where(delta.abs() < 1e-8, rgb, out)


cr.perceptual_luma, cr.apply = perceptual_luma, apply  # importing patches

if __name__ == "__main__":
    sys.argv = sys.argv[1:]
    runpy.run_path(sys.argv[0], run_name="__main__")
