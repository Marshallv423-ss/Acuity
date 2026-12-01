"""Phase 3c: separability of candidate regional severity cues (BSDS train). Per 64 px cell, unpaired AUC between
variant pairs (sharp vs mild etc.) and Spearman correlation with the per-image oracle near-band gain.
Usage: python sev_cues.py [split] [count]"""
import sys, json
import torch
import torch.nn.functional as F
from benchmark_spatial import datasets

CELL = 64


def cell_sum(x):
    return F.avg_pool2d(x, CELL, divisor_override=1)


def cues(rgb):
    g = rgb[:, 1:2].clamp(0, 1)
    p = F.pad(g, (2, 2, 2, 2), mode="replicate")
    t = lambda dx, dy: p[:, :, 2 + dy:2 + dy + g.shape[2], 2 + dx:2 + dx + g.shape[3]]
    c = g
    out = {}
    ov = tv = 0
    for (lx, ly), (rx, ry) in (((-1, 0), (1, 0)), ((0, -1), (0, 1))):
        a, b = c - t(lx, ly), t(rx, ry) - c
        ov = ov + torch.where(a * b > 0, torch.minimum(a.abs(), b.abs()), torch.zeros_like(a))
        tv = tv + a.abs() + b.abs()
    sov, stv = cell_sum(ov), cell_sum(tv).clamp_min(1e-6)
    out["R"] = 2 * sov / stv
    lap = c - 0.25 * (t(-1, 0) + t(1, 0) + t(0, -1) + t(0, 1))
    grad = (t(1, 0) - c).abs() + (t(0, 1) - c).abs()
    out["lap/grad L1"] = cell_sum(lap.abs()) / cell_sum(grad).clamp_min(1e-6)
    out["lap/grad L2"] = (cell_sum(lap.square()) / cell_sum(grad.square()).clamp_min(1e-9)).sqrt()
    chk = (c - t(1, 0) - t(0, 1) + t(1, 1)).abs()
    out["checker/grad"] = cell_sum(chk) / cell_sum(grad).clamp_min(1e-6)
    d1 = (t(1, 0) - c).square() + (t(0, 1) - c).square()
    d2 = (t(2, 0) - c).square() + (t(0, 2) - c).square()
    out["d1/d2 L2"] = cell_sum(d1) / cell_sum(d2).clamp_min(1e-9)
    # edge concentration: weighted mean of |dx| / (|dx(-1)|+|dx|+|dx(+1)|) at |dx| local maxima
    dx = t(1, 0) - c
    pdx = F.pad(dx, (1, 1, 0, 0), mode="replicate")
    l, r = pdx[..., :-2], pdx[..., 2:]
    peak = (dx.abs() >= l.abs()) & (dx.abs() >= r.abs())
    conc = dx.abs() / (l.abs() + dx.abs() + r.abs() + 1e-6)
    wgt = dx.abs() * peak
    out["edge conc"] = cell_sum(conc * wgt) / cell_sum(wgt).clamp_min(1e-6)
    return {k: v.flatten(1) for k, v in out.items()}


def auc(a, b):
    a, b = a.flatten(), b.flatten()
    return ((a[:, None] > b[None, :]).float().mean() + 0.5 * (a[:, None] == b[None, :]).float().mean()).item()


if __name__ == "__main__":
    split = sys.argv[1] if len(sys.argv) > 1 else "train"
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 48
    ids, truth, inputs = datasets(split, count)
    vals = {}
    for fam, name, x in inputs:
        with torch.no_grad():
            vals[f"{fam}/{name}"] = cues(x.cuda()[:, :3])
    pairs = [("sharp/native", "blur/mild"), ("sharp/native", "blur/taa"), ("sharp/native", "upscale/lanczos75"),
             ("blur/mild", "blur/moderate"), ("blur/taa", "blur/moderate"), ("blur/moderate", "blur/severe"),
             ("sharp/native", "alias/subpixel"), ("sharp/native", "noise/grain")]
    names = list(next(iter(vals.values())))
    print("pair".ljust(40) + "".join(n[:12].rjust(13) for n in names))
    res = {}
    for a, b in pairs:
        row = [max(auc(vals[a][n], vals[b][n]), 1 - auc(vals[a][n], vals[b][n])) for n in names]
        res[f"{a} vs {b}"] = dict(zip(names, row))
        print(f"{a} vs {b}".ljust(40) + "".join(f"{v:13.3f}" for v in row))
    print("\nmeans per variant")
    for k, v in vals.items():
        print(k.ljust(22) + "".join(f"{v[n].mean().item():13.4f}" for n in names))
    json.dump(res, open(f"research/claude_sev_cues_{split}.json", "w"), indent=1)
