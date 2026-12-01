"""Phase 5: scale-relative severity cues (re-blur TV loss, step-1 vs step-2 overlap) vs R. Per-cell unpaired AUC
on BSDS train, as sev_cues.py. Usage: python sev_cues2.py [split] [count] -> research/claude_sev_cues2_<split>.json"""
import sys, json
import torch
import torch.nn.functional as F
from benchmark_spatial import datasets
from sev_cues import cell_sum, auc


def shifts(g, r=2):
    p = F.pad(g, (r,) * 4, mode="replicate")
    return lambda dx, dy: p[:, :, r + dy:r + dy + g.shape[2], r + dx:r + dx + g.shape[3]]


def ratio(g, s=1):
    t = shifts(g, s)
    ov = tv = 0
    for (lx, ly), (rx, ry) in (((-s, 0), (s, 0)), ((0, -s), (0, s))):
        a, b = g - t(lx, ly), t(rx, ry) - g
        ov = ov + torch.where(a * b > 0, torch.minimum(a.abs(), b.abs()), torch.zeros_like(a))
        tv = tv + a.abs() + b.abs()
    return cell_sum(ov), cell_sum(tv)


def blur(g, k):
    k = torch.tensor(k, device=g.device, dtype=g.dtype); k = k / k.sum(); n = len(k)
    g = F.conv2d(F.pad(g, (n // 2, n // 2, 0, 0), mode="replicate"), k.view(1, 1, 1, n))
    return F.conv2d(F.pad(g, (0, 0, n // 2, n // 2), mode="replicate"), k.view(1, 1, n, 1))


def cues(rgb):
    g = rgb[:, 1:2].clamp(0, 1)
    out = {}
    o1, t1 = ratio(g, 1)
    o2, t2 = ratio(g, 2)
    R1, R2 = 2 * o1 / t1.clamp_min(1e-6), 2 * o2 / t2.clamp_min(1e-6)
    out["R"] = R1
    out["R2"] = R2
    out["R1-R2"] = R1 - R2
    out["tv1/tv2"] = t1 / t2.clamp_min(1e-6)
    for name, k in (("rb3", (1, 2, 1)), ("rb5", (1, 4, 6, 4, 1))):
        ob, tb = ratio(blur(g, k), 1)
        out[name + " tv"] = tb / t1.clamp_min(1e-6)  # TV retained after re-blur: high = already blurred
        out[name + " dR"] = 2 * ob / tb.clamp_min(1e-6) - R1
    return {k: v.flatten(1) for k, v in out.items()}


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
    print("pair".ljust(36) + "".join(n[:9].rjust(10) for n in names))
    res = {}
    for a, b in pairs:
        row = [max(auc(vals[a][n], vals[b][n]), 1 - auc(vals[a][n], vals[b][n])) for n in names]
        res[f"{a} vs {b}"] = dict(zip(names, row))
        print(f"{a} vs {b}".ljust(36) + "".join(f"{v:10.3f}" for v in row))
    # image-level (mean over cells) AUC for the key pairs
    print("\nimage-level AUC")
    for a, b in pairs[:3]:
        row = [max(auc(vals[a][n].mean(1), vals[b][n].mean(1)), 1 - auc(vals[a][n].mean(1), vals[b][n].mean(1))) for n in names]
        res[f"img {a} vs {b}"] = dict(zip(names, row))
        print(f"{a} vs {b}".ljust(36) + "".join(f"{v:10.3f}" for v in row))
    print("\nmeans per variant")
    for k, v in vals.items():
        print(k.ljust(22) + "".join(f"{v[n].mean().item():10.4f}" for n in names))
    json.dump(res, open(f"research/claude_sev_cues2_{split}.json", "w"), indent=1)
