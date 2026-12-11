"""P22 W28: edge-asymmetric HDR apply, mirror screening. The shader turns the working-domain correction delta into a
linear-light change with the curve's slope at the pixel itself (target = f^-1(c + delta)). Blur happens in linear light,
so at a highlight edge the dark side is lifted by spill and needs a larger linear-light correction than its own slope
gives. Variant: linear change = delta * (dY/dc) evaluated at c + K (m - c), m = local mean working luma (R x R box);
K = 0 is the shipped apply. Levels probe (stripes 1:4, Gaussian blur 0.8 in linear light), PQ-code RMSE vs the sharp
reference per luminance band, and RMSE on the dark and bright halves separately, for scRGB / HDR10 / HLG.
usage: python _p22_w28.py [K ...]   (env P22_R box size, default 3; P22_S strength, default 1.6)"""
import os, sys
import torch, torch.nn.functional as F
import candidate_ref as cr, _p9_pareto
cr.BAND = _p9_pareto.SHIP_BAND
from candidate_ref import Controls, encode_hdr, decode_hdr
from _p21_dof import gblur
from _p21_hdrlevels import enc, dec, PQ, LEVELS, W, BH

_apply = cr.apply
K = 0.0
R = int(os.environ.get("P22_R", "3"))


def to_lin(c, space):  # working luma -> linear luminance (shader units)
    if space == 2:
        r = torch.where(c <= 0.5, c / (1 - c.clamp(max=0.5)), torch.exp2(5.7707802 * (c.clamp_min(0.5) - 0.5)))
        return r * r
    return decode_hdr(c, space)


def to_work(y, space):
    if space == 2:
        r = y.clamp_min(0).sqrt()
        return torch.where(r <= 1, r / (1 + r), 0.5 + 0.0866434 * torch.log2(y.clamp_min(1)))
    return encode_hdr(y, space)


def apply_asym(rgb, luma, delta, confidence, space=1, debug=0):
    if K == 0 or space not in (2, 3, 4) or debug:
        return _apply(rgb, luma, delta, confidence, space, debug)
    m = F.avg_pool2d(luma, R, 1, R // 2, count_include_pad=False)
    p = luma + K * (m - luma)
    e = 1e-3
    slope = (to_lin(p + e, space) - to_lin(p - e, space)) / (2 * e)
    y0 = to_lin(luma, space)
    d2 = to_work((y0 + delta * slope).clamp_min(0), space) - luma
    return _apply(rgb, luma, torch.where(delta.abs() < 1e-8, delta, d2), confidence, space, debug)


cr.apply = apply_asym


def probe(S):
    global K
    xs = torch.arange(W, device="cuda"); stripe = ((xs // 32) % 2).float()
    out = {}
    for sp in (2, 3, 4):
        cap = {4: 1000}.get(sp, 1e9)
        bands = [lo for lo in LEVELS if 4 * lo <= cap]
        ref = torch.cat([(lo * (1 + 3 * stripe)).view(1, W).repeat(BH, 1) for lo in bands], 0)[None, None].repeat(1, 3, 1, 1)
        x = enc(gblur(ref, 0.8), sp)
        y = cr.spatial(x, Controls(strength=S), space=sp)
        assert torch.isfinite(y).all()
        yo, yr = PQ(dec(y, sp)[:, 1]), PQ(ref[:, 1])
        bright = (stripe > 0).view(1, W)
        for i, lo in enumerate(bands):
            sl = slice(i * BH + 8, (i + 1) * BH - 8)
            o, t = yo[0, sl, 40:W - 40], yr[0, sl, 40:W - 40]; b = bright[:, 40:W - 40].expand_as(o)
            e2 = (o - t).square()
            out[(sp, lo)] = (float(e2.mean().sqrt()), float(e2[~b].mean().sqrt()), float(e2[b].mean().sqrt()),
                             float((o - t)[b].max()), float((t - o)[~b].max()))
    return out


if __name__ == "__main__":
    S = float(os.environ.get("P22_S", "1.6"))
    Ks = [float(k) for k in sys.argv[1:]] or [0.0, 0.5, 1.0]
    res = {}
    for k in Ks:
        K = k; res[k] = probe(S)
    for sp in (2, 3, 4):
        for lo in LEVELS:
            if (sp, lo) not in res[Ks[0]]: continue
            print(f"space {sp} {lo:7g} nits  " + "  ".join(
                f"K{k:g}: rmse {res[k][(sp, lo)][0]:5.2f} (dark {res[k][(sp, lo)][1]:5.2f} bright {res[k][(sp, lo)][2]:5.2f}) over {res[k][(sp, lo)][3]:5.1f} under {res[k][(sp, lo)][4]:5.1f}"
                for k in Ks))
