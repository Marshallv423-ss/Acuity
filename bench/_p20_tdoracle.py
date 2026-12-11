"""P20 H13 oracle (screening): where does the tangent detail term help or hurt? On the frozen independent set mosaic
(_p20_crossing.py: 24 Kodak + 24 Urban100), degradations gauss0.9 (where H4 found the term costs Kodak texture),
taa8 and lanczos70_bicubic (where it helps Urban100), Strength 2.0 / 3.2, pixel path: A = P19, B = P19 without the term
(X_TDETAIL=0). Per pixel (luma): effect e = A - B, benefit b = |B - ref| - |A - ref| (> 0: the term helps). Candidate
cues from the degraded input only (5x5 structure tensor, sigma 1): coherence, centre gradient / window gradient (edge
pixel), minor eigenvalue / local variance, along-tangent vs across second differences, local 5x5 range. For a cue gate
w = 1 where the cue says "edge-like", 0 otherwise, the gated output B + w e is scored: squared-error change vs A and vs B
per source, so a useful cue keeps Urban100's gain and removes Kodak's loss.
usage: python _p20_tdoracle.py out.json p19.fx notd.fx"""
import json, sys
from pathlib import Path
import numpy as np, torch
import torch.nn.functional as F
import os as _os, native_baselines as _nb
if _os.environ.get("P20_WORK"):
    _nb.WORK = Path(_os.environ["P20_WORK"]).resolve(); _nb.WORK.mkdir(parents=True, exist_ok=True)
import indep_data as ind
from acuity_gpu import draw
from candidate_ref import Controls
from methods import luma
from common import q8
from _p20_crossing import mosaic

def gauss(x, s=1.0):
    k = torch.exp(-torch.arange(-2, 3, device=x.device, dtype=torch.float32) ** 2 / (2 * s * s)); k = k / k.sum()
    x = F.pad(x[None, None], (2, 2, 2, 2), mode="replicate")
    return F.conv2d(F.conv2d(x, k.view(1, 1, 1, 5)), k.view(1, 1, 5, 1))[0, 0]

def shift(x, dy, dx):
    return torch.roll(x, (dy, dx), (0, 1))

def bil(x, oy, ox):  # sample x at (y + oy, x + ox), per-pixel offsets
    H, W = x.shape
    yy, xx = torch.meshgrid(torch.arange(H, device=x.device, dtype=torch.float32), torch.arange(W, device=x.device, dtype=torch.float32), indexing="ij")
    g = torch.stack(((xx + ox + 0.5) / W * 2 - 1, (yy + oy + 0.5) / H * 2 - 1), -1)[None]
    return F.grid_sample(x[None, None], g, mode="bilinear", padding_mode="border", align_corners=False)[0, 0]

def cues(L):
    gx = 0.5 * (shift(L, 0, -1) - shift(L, 0, 1)); gy = 0.5 * (shift(L, -1, 0) - shift(L, 1, 0))
    jxx, jyy, jxy = gauss(gx * gx), gauss(gy * gy), gauss(gx * gy)
    tr = jxx + jyy; det = (jxx - jyy) ** 2 + 4 * jxy ** 2
    l1 = 0.5 * (tr + det.sqrt()); l2 = 0.5 * (tr - det.sqrt())
    coh = (det.sqrt() / (tr + 1e-8))
    ang = 0.5 * torch.atan2(2 * jxy, jxx - jyy)  # gradient (normal) direction
    nx, ny = torch.cos(ang), torch.sin(ang); tx, ty = -ny, nx
    edge = (gx * gx + gy * gy) / (tr + 1e-8)  # centre gradient energy / window mean: > 1 on the edge line
    mean = gauss(L); var = gauss(L * L) - mean * mean
    minor = l2 / (var + 1e-6)
    dtt = (bil(L, 2 * ty, 2 * tx) + bil(L, -2 * ty, -2 * tx) - 2 * L).abs()
    dnn = (bil(L, 2 * ny, 2 * nx) + bil(L, -2 * ny, -2 * nx) - 2 * L).abs()
    ratio = dtt / (dnn + dtt + 1e-6)
    rng = F.max_pool2d(L[None, None], 5, 1, 2)[0, 0] + F.max_pool2d(-L[None, None], 5, 1, 2)[0, 0]
    g2 = lambda y, x: (0.5 * (shift(L, y, x - 1) - shift(L, y, x + 1))) ** 2 + (0.5 * (shift(L, y - 1, x) - shift(L, y + 1, x))) ** 2
    # main-pass version: centre gradient energy over the mean of centre + 4 axial neighbours (13 taps the shader reads)
    # shift(L, y, x) gives the texel at offset (-y, -x); the cross is symmetric, so the sign does not matter
    gc = g2(0, 0); cross = (gc + g2(1, 0) + g2(-1, 0) + g2(0, 1) + g2(0, -1)) / 5
    edge5 = gc / (cross + 1e-8)
    return {"coh": coh, "edge": edge, "minor": minor, "ratio": ratio, "range": rng, "edge5": edge5}

GATES = {"edge>1": lambda c: c["edge"] > 1.0, "edge>0.7": lambda c: c["edge"] > 0.7,
         "edge5>1": lambda c: c["edge5"] > 1.0, "edge5>0.8": lambda c: c["edge5"] > 0.8, "edge5>1.2": lambda c: c["edge5"] > 1.2,
         "edge5 ramp 0.6-1.2": lambda c: ((c["edge5"] - 0.6) / 0.6).clamp(0, 1),
         "edge5 ramp 0.8-1.4": lambda c: ((c["edge5"] - 0.8) / 0.6).clamp(0, 1),
         "edge ramp 0.5-1.2": lambda c: ((c["edge"] - 0.5) / 0.7).clamp(0, 1)}

@torch.inference_mode()
def main(out, sa, sb):
    ids, truth = ind.load_truth()
    fam = {n: f for f in ind.FAMILIES for n in ind.FAMILIES[f]}
    src = ["urban" if "urban" in str(i).lower() or "img_" in str(i).lower() else "kodak" for i in ids]
    srcmap = torch.from_numpy(np.array([1.0 if s == "urban" else 0.0 for s in src], dtype=np.float32)).view(6, 8)
    srcmap = srcmap.repeat_interleave(256, 0).repeat_interleave(256, 1).cuda() > 0.5
    ref = luma(mosaic(truth.cuda())[None])[0, 0]
    res = {}
    for d in ("gauss0.9", "taa8", "lanczos70_bicubic"):
        x = mosaic(ind.degrade(truth, fam[d], d).cuda())
        c = cues(luma(x[None])[0, 0])
        for S in (2.0, 3.2):
            ya, yb = (luma(q8(draw(x, Controls(strength=S), compute=False, shader=Path(sh).resolve())[:3].clamp(0, 1)[None]))[0, 0] for sh in (sa, sb))
            e = ya - yb
            for srcname, msk in (("kodak", ~srcmap), ("urban", srcmap)):
                sse = lambda y: float(((y - ref) ** 2)[msk].sum())
                base_b, base_a = sse(yb), sse(ya)
                row = {"term": 100 * (base_a / base_b - 1)}
                for gname, gate in GATES.items():
                    w = gate(c).float()
                    row[gname] = 100 * (sse(yb + w * e) / base_b - 1)
                    row[gname + " cov"] = float((w * e.abs())[msk].sum() / (e.abs()[msk].sum() + 1e-9))
                res[f"{d} S{S} {srcname}"] = row
                print(f"{d} S{S} {srcname}: term {row['term']:+.2f}% | " + " ".join(f"{g} {row[g]:+.2f}%" for g in GATES), flush=True)
    json.dump(res, open(out, "w"), indent=1)

if __name__ == "__main__":
    main(*sys.argv[1:4])
