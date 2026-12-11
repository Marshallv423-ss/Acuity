"""P21 R1 screening: regional cell size (multiscale cells). Mirror (candidate_ref, HQ, TANGENT 0 model) with the regional
statistics on C px cells (C/8 blocks per side; 3x3 median and hardware-style bilinear as shipped) vs 64 px (P21_CELL_PART=m|q|ms: ms = softness on C px cells, noise floor of the parent 64 px cell stored per C px cell (shader form); only the softness or only the noise floor on C px cells); P20_TILES tiles
per set (default 8), Strength grid, matched g_mid report as _p20_sets.py. usage: python _p21_cells.py out.json C split ..."""
import json, os, sys
import numpy as np, torch
import torch.nn.functional as F
from pathlib import Path
import candidate_ref as cr
import _p9_pareto
from _p9_pareto import data, spec_power
cr.BAND = _p9_pareto.SHIP_BAND  # _p9_pareto sets BAND = None (P8 baselines); restore the shipping band term
from _p20_sets import SS, KEYS, report
from restoration_metrics import ImageMetrics
from methods import luma
from common import q8

_regional = cr.regional


def bilinear(cells, h, w, C):
    ch, cw = cells.shape[-2:]; dev = cells.device
    u = (torch.arange(w, device=dev, dtype=torch.float32) + 0.5) / C - 0.5
    v = (torch.arange(h, device=dev, dtype=torch.float32) + 0.5) / C - 0.5
    u0, v0 = u.floor(), v.floor(); fu, fv = (u - u0).view(1, 1, 1, w), (v - v0).view(1, 1, h, 1)
    x0, x1 = u0.long().clamp(0, cw - 1), (u0.long() + 1).clamp(0, cw - 1); y0, y1 = v0.long().clamp(0, ch - 1), (v0.long() + 1).clamp(0, ch - 1)
    g = lambda yy, xx: cells[:, :, yy][:, :, :, xx]
    return torch.lerp(torch.lerp(g(y0, x0), g(y0, x1), fu), torch.lerp(g(y1, x0), g(y1, x1), fu), fv)


def regional_c(rgb, space=1, C=64):
    k = C // 8
    q = cr.slope_cue(rgb, space); n, _, h, w = q.shape
    p = F.pad(q, (1, 1, 1, 1), mode="replicate"); t = lambda dx, dy: p[:, :, 1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
    ov = tv = 0
    for (lx, ly), (rx, ry) in (((-1, 0), (1, 0)), ((0, -1), (0, 1))):
        a, b = q - t(lx, ly), t(rx, ry) - q
        ov = ov + torch.where(a * b > 0, torch.minimum(a.abs(), b.abs()), torch.zeros_like(a)); tv = tv + a.abs() + b.abs()
    chk = ((t(-1, -1) - t(0, -1)) - (t(-1, 0) - q)).abs() + ((q - t(1, 0)) - (t(0, 1) - t(1, 1))).abs()
    mask = torch.zeros(8, 8, device=q.device)
    for row, col in cr.SAMPLES: mask[row, col] = 1
    bh, bw = (h + 7) // 8, (w + 7) // 8; ch, cw = (bh + k - 1) // k, (bw + k - 1) // k
    mask = mask.repeat(bh, bw)[:h, :w].expand_as(q)
    stats = torch.cat((ov * mask, tv * mask, chk * mask, mask), 1)
    blocks = F.avg_pool2d(F.pad(stats, (0, 8 * bw - w, 0, 8 * bh - h)), 8, divisor_override=1)
    valid = blocks[:, 3:] > 0
    sums = F.avg_pool2d(F.pad(blocks[:, :2] * valid, (0, k * cw - bw, 0, k * ch - bh)), k, divisor_override=1)
    ratio = torch.where(sums[:, 1:] > cr.ADAPT_FLAT, 2 * sums[:, :1] / sums[:, 1:].clamp_min(1e-30), torch.full_like(sums[:, 1:], cr.ADAPT_PIVOT))
    quiet = torch.where(valid, blocks[:, 2:3] / (2 * blocks[:, 3:]).clamp_min(1e-30), torch.full_like(valid, 1e6, dtype=q.dtype))
    quiet = -F.max_pool2d(F.pad(-quiet, (0, k * cw - bw, 0, k * ch - bh), value=-1e6), k)
    quiet = torch.where(quiet < 1e5, quiet, torch.zeros_like(quiet))
    med = F.unfold(F.pad(ratio, (1, 1, 1, 1), mode="replicate"), 3).median(1).values.view_as(ratio)
    m = (1 + cr.ADAPT_SLOPE * (med - cr.ADAPT_PIVOT)).clamp(cr.ADAPT_LOW, cr.ADAPT_HIGH)
    if C != 64 and os.environ.get("P21_CELL_PART") == "ms":  # shader form: noise floor = the parent 64 px cell's minimum, stored per C px cell
        r = 64 // C
        qp = -F.max_pool2d(F.pad(-torch.where(valid, blocks[:, 2:3] / (2 * blocks[:, 3:]).clamp_min(1e-30), torch.full_like(valid, 1e6, dtype=q.dtype)),
                                 (0, 8 * ((bw + 7) // 8) - bw, 0, 8 * ((bh + 7) // 8) - bh), value=-1e6), 8)
        qp = torch.where(qp < 1e5, qp, torch.zeros_like(qp))
        qc = qp.repeat_interleave(r, 2).repeat_interleave(r, 3)[..., :ch, :cw]
        return bilinear(m, h, w, C), bilinear(qc, h, w, C)
    if C != 64 and os.environ.get("P21_CELL_PART") in ("m", "q"):  # ablation: only the softness (m) or the noise floor (q) on C px cells
        m64, q64 = regional_c(rgb, space, 64)
        return (bilinear(m, h, w, C), q64) if os.environ["P21_CELL_PART"] == "m" else (m64, bilinear(quiet, h, w, C))
    return bilinear(m, h, w, C), bilinear(quiet, h, w, C)


@torch.inference_mode()
def main(out, C, splits):
    N = int(os.environ.get("P20_TILES", "8"))
    m = ImageMetrics("cuda", dists=True); res = json.load(open(out)) if Path(out).exists() else {}
    for split in splits:
        if split in res: continue
        rows = {f"{t} S{S}": {k: [] for k in KEYS + ("g_mid",)} for t in "AB" for S in SS}; n = 0
        for grp, x, ref in data(split):
            for i in range(x.shape[0]):
                if n >= N: break
                n += 1; xi, ri = x[i:i + 1], ref[i:i + 1]; pin = spec_power(luma(xi)[:, 0], 0.10, 0.30)
                for t, c in (("A", 64), ("B", C)):
                    cr.regional = (lambda rgb, space=1, c=c: regional_c(rgb, space, c))
                    for S in SS:
                        y = q8(cr.spatial(xi[:, :3], cr.Controls(strength=S)).clamp(0, 1))
                        sc = m.score(y, ri); r = rows[f"{t} S{S}"]
                        for k in KEYS: r[k].append(float(torch.as_tensor(sc[k]).float().mean()))
                        r["g_mid"].append(float((spec_power(luma(y)[:, 0], 0.10, 0.30) / pin).sqrt().mean()))
            if n >= N: break
        res[split] = rows; json.dump(res, open(out, "w")); report(split, rows)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3:])
