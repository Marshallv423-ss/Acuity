"""DZ1 (new input, Tier 1; Arm Bistro development data, the only set with engine depth): does the depth buffer, which
ReShade can expose to effects (unlike motion vectors), tell P16 where to sharpen less or more?
Depth edge map E (1080p): device depth d (540p, standard mapping: view z ~ 1/(1 - d)) -> log z, bilinear 2x upsample,
E = clamp(max |log z_i - log z_c| over the 5x5 neighbourhood / 0.1, 0, 1) (silhouettes and their halo reach).
Variants: y = x + (1 - a E)(P16_S(x) - x), a = 0.5, 1 (attenuate at silhouettes) and -0.5 (boost there), each matched
to family-mean g_mid 1.15 / 1.25 on a Strength grid; relative LPIPS and detail RMSE vs P16 at the same target.
Splits: arm_nss (NSS output) and arm_test (Acuity's TAAU output). -> research/claude_p17d_dz1.json"""
import json
import numpy as np, torch, torch.nn.functional as F
import arm_data as ad
import ng_proto as ng
from srgd_data import TILES
from _p17m_multiframe import gmid, band
from common import q8
from restoration_metrics import ImageMetrics

GRID = (0.3, 0.5, 0.8, 1.1, 1.5, 2.0, 2.6, 3.2)
TARGETS = (1.15, 1.25)
A = (0.5, 1.0, -0.5)


def edge_map(frame):
    d = torch.from_numpy(ad.Seq().get("depth", frame).astype(np.float32))[None]  # (1, 1, 540, 960)
    lz = -torch.log((1 - d).clamp_min(1e-7))
    lz = F.interpolate(lz, scale_factor=2, mode="bilinear", align_corners=False)
    t = ng.taps(lz, 2)
    m = torch.stack([(t(i, j) - lz).abs() for i in range(-2, 3) for j in range(-2, 3)]).amax(0)
    return (m / 0.1).clamp(0, 1)[0]  # (1, 1080, 1920)


def depth_tiles(loader):
    info = []; key, x, r = next(loader(info=info))
    acc = [i for i in info if i["accepted"]]
    tile_y = {tx: ty for tx, ty in TILES}
    E = []
    for i in acc:
        e = edge_map(i["frame"]); tx = i["tile"]; ty = tile_y[tx]
        E.append(e[:, ty:ty + 512, tx:tx + 512][:, 16:-16, 16:-16])
    return key, x, r, torch.stack(E)


@torch.inference_mode()
def main():
    im = ImageMetrics("cuda", dists=False); res = {}
    for split, loader in (("arm_nss", ad.load_nss), ("arm_test", ad.load)):
        key, x, ref, E = depth_tiles(loader); x, ref, E = x.cuda(), ref.cuda(), E.cuda()
        row = {"tiles": int(x.shape[0]), "edge_fraction": float((E > 0.5).float().mean())}
        meths = {"P16": lambda S: q8(ng.p15(S)(x)[:, :3].clamp(0, 1))}
        for a in A:
            meths[f"DZ a{a}"] = (lambda a: lambda S: q8((x + (1 - a * E) * (ng.p15(S)(x)[:, :3] - x)).clamp(0, 1)))(a)
        for n, f in meths.items():
            g = [float(gmid(x, f(S)).mean()) for S in GRID]
            for t in TARGETS:
                S = float(np.interp(t, g, GRID)); y = f(S)
                row[f"{n} {t}"] = {"S": S, "lpips": float(torch.as_tensor(im.score(y, ref)["lpips"]).float().mean()),
                                   "detail_rmse": float(255 * (band(y) - band(ref)).square().mean().sqrt())}
        for n in meths:
            if n == "P16": continue
            for t in TARGETS:
                b, c = row[f"P16 {t}"], row[f"{n} {t}"]
                row[f"rel {n} {t}"] = {"lpips_pct": 100 * (c["lpips"] / b["lpips"] - 1), "d_detail": c["detail_rmse"] - b["detail_rmse"]}
        res[split] = row
        print(split, row["tiles"], f"edges {row['edge_fraction']:.3f}", " | ".join(
            f"{k[4:]}: {v['lpips_pct']:+.2f}% det {v['d_detail']:+.3f}" for k, v in row.items() if k.startswith("rel ")), flush=True)
    json.dump(res, open("research/claude_p17d_dz1.json", "w"), indent=1)


if __name__ == "__main__":
    main()
