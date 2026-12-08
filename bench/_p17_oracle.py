"""P17-O1: quality potential of better local estimation (where to sharpen), measured with an oracle.
P16's own correction d = P16(x; S0) - x (a luma shift) is redistributed by a per-tile gain map G fitted to the
reference: in each t x t tile, G makes the band-pass (DoG 0.6/1.6, ~0.1-0.35 c/px) energy of x + G*d equal to the
reference's. G is clipped to [0, 4] and upsampled bilinearly. Series (k scales the whole correction; interpolated
at matched intensity by _ng_matched.py):
  U a{k}      x + k*d            uniform scaling of P16's own allocation (the control)
  O{t} a{k}   x + k*G_t*d        oracle allocation, tile t in {32, 64}
  P16 HQ S{S} P16 at Strength S  (its intensity curve; for reference)
If O beats U at matched g_mid/g_grad, a predictor of G from the input alone is worth building (P17-L1).
Dev data only (CGVQD dev, FH6 dev, BSDS val); the oracle uses the reference, so it is an upper bound, never a method.
Usage: python _p17_oracle.py <split> <out.json> [S0]"""
import json, sys, time
import torch
import torch.nn.functional as F
import candidate_ref as cr
import ng_proto as ng
from candidate_ref import Controls, spatial
from _p9_pareto import data, spec_power
from _ng_eval import grad_rms
from restoration_metrics import ImageMetrics
from methods import luma
from common import q8

K_GRID = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5)
S_GRID = (0.4, 0.8, 1.2, 1.6, 2.4, 3.2)


def band(y):
    return ng.gblur(y, 0.6) - ng.gblur(y, 1.6)


def tile_mean(v, t):
    h, w = v.shape[-2:]
    v = F.pad(v, (0, (-w) % t, 0, (-h) % t), mode="replicate")
    return F.avg_pool2d(v, t, t)


def oracle_gain(lx, d, lr, t, gmax=4.0):
    bx, bd, br = band(lx), band(d), band(lr)
    A, B = tile_mean(bd * bd, t), tile_mean(bx * bd, t)
    C = tile_mean(bx * bx, t) - tile_mean(br * br, t)
    disc = B * B - A * C
    G = torch.where(disc >= 0, (-B + disc.clamp_min(0).sqrt()) / A.clamp_min(1e-12), -B / A.clamp_min(1e-12))
    G = torch.where(A > 1e-10, G, torch.ones_like(G)).clamp(0, gmax)
    h, w = lx.shape[-2:]
    up = F.interpolate(G, scale_factor=t, mode="bilinear", align_corners=False)
    return up[..., :h, :w]


def p16(x, S):
    cr.BAND = ng.SHIP_BAND
    return spatial(x, Controls(strength=S), False)


@torch.inference_mode()
def main(split, out, S0=0.8):
    m = ImageMetrics("cuda", dists=False)
    rows, t0 = {}, time.time()
    for i, (grp, x, ref) in enumerate(data(split)):
        item = f"{grp}#{i}"
        lx, lr = luma(x), luma(ref)
        d = (p16(x, S0)[:, :3] - x[:, :3]).mean(1, keepdim=True)
        cands = {}
        for k in K_GRID: cands[f"U a{k}"] = (k, None)
        Gs = {t: oracle_gain(lx, d, lr, t) for t in (32, 64)}
        for t, G in Gs.items():
            for k in K_GRID: cands[f"O{t} a{k}"] = (k, G)
        l0 = lx[:, 0]
        pin_mid, pin_hf, pin_g = spec_power(l0, 0.10, 0.30), spec_power(l0, 0.40, 0.50), grad_rms(l0)

        def score(y):
            y = q8(y[:, :3].clamp(0, 1)); ly = luma(y)[:, 0]; s = m.score(y, ref)
            r = {k: float(torch.as_tensor(s[k]).float().mean()) for k in ("lpips", "psnr", "detail_rmse", "gradient_rmse", "texture_db", "low_detail_rmse")}
            r["g_mid"] = float((spec_power(ly, 0.10, 0.30) / pin_mid).sqrt().mean())
            r["g_hf"] = float((spec_power(ly, 0.40, 0.50) / pin_hf).sqrt().mean())
            r["g_grad"] = float((grad_rms(ly) / pin_g).mean())
            r["oor"] = float(torch.as_tensor(s["out_of_range"]).float().mean())
            r["change_rms"] = float(1000 * (ly - l0).square().mean().sqrt())
            return r
        res = {}
        for name, (k, G) in cands.items():
            res[name] = score(ng.apply_luma(x, k * d * (1.0 if G is None else G)))
        for S in S_GRID: res[f"P16 HQ S{S}"] = score(p16(x, S))
        res["Input"] = score(x)
        for t, G in Gs.items():
            res[f"_G{t}"] = {"mean": float(G.mean()), "std": float(G.std()), "zero": float((G < 0.05).float().mean()), "max": float((G > 3.95).float().mean())}
        rows.setdefault(grp, {})[item] = res
        print(f"{item} done {time.time() - t0:.0f}s G32 mean {res['_G32']['mean']:.2f} std {res['_G32']['std']:.2f}", flush=True)
    json.dump(rows, open(out, "w"), indent=0)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 0.8)
