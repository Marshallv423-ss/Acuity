"""P17 thin-feature probe. Synthetic 1- and 2-px bright and dark lines (and a 1-px dot grid) on mid-grey, Gaussian
blurred (sigma 0.7, 1.0), 8-bit. For each method: peak recovery = restored line contrast / true line contrast, and
halo = the strongest opposite-sign excursion beside the line (2-4 px away) relative to the background, in codes.
A good restorer raises peak recovery toward 1 without a halo. Usage: python _p17_lines.py <out.json>"""
import json, sys
import torch
import ng_proto as ng
import p17_sets as p
from common import q8


def scene(width, sign, sigma, n=96):
    x = torch.full((1, 3, n, n), 0.5, device="cuda")
    c = n // 2
    x[..., :, c:c + width] = 0.5 + sign * 0.35
    return ng.gblur(x.view(3, 1, n, n), sigma).view(1, 3, n, n) if sigma else x


def measure(out, truth, width):
    n = out.shape[-1]; c = n // 2
    prof = out[0, 1, n // 4:3 * n // 4].mean(0); tprof = truth[0, 1, n // 4:3 * n // 4].mean(0)
    bg = 0.5
    peak = (prof[c:c + width] - bg).abs().max() / (tprof[c:c + width] - bg).abs().max()
    side = torch.cat((prof[c - 4:c - 1], prof[c + width + 1:c + width + 4])) - bg
    sign = torch.sign(tprof[c] - bg)
    halo = float((-side * sign).clamp_min(0).max() * 255)
    return float(peak), halo


@torch.inference_mode()
def main(out):
    meth = {}
    for S in (0.8, 1.2, 1.6, 2.4, 3.2):
        meth[f"P16 S{S}"] = ng.p15(S)
        for pp in (0.5, 1.0, 1.5): meth[f"SPg{pp} S{S}"] = p.with_toggles(ng.p15(S), LIMIT_SP=(0.8, pp, True))
        meth[f"P17c S{S}"] = p.combo(S, ((3.0, 0.33),), 2.0, sp=1.0)
    for a in (0.5, 1.0): meth[f"USM1.0 a{a}"] = __import__("_p9_pareto").usm(1.0, a)
    res = {}
    for name, f in meth.items():
        row = {}
        for width in (1, 2):
            for sign in (1, -1):
                for sigma in (0.7, 1.0):
                    t = scene(width, sign, 0); x = q8(scene(width, sign, sigma))
                    pk, h = measure(q8(f(x)[:, :3]), t, width); pk0, _ = measure(x, t, width)
                    row[f"w{width}{'+' if sign > 0 else '-'}s{sigma}"] = (round(pk, 3), round(h, 2), round(pk0, 3))
        res[name] = row
        pk = sum(v[0] for v in row.values()) / len(row); hl = max(v[1] for v in row.values())
        print(f"{name:14s} mean peak recovery {pk:.3f} (input {sum(v[2] for v in row.values()) / len(row):.3f}) max halo {hl:.2f} codes", flush=True)
    json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
