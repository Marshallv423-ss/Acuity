"""P20 H4 (research/P20_RESEARCH.md): does the tangent detail term (ramped in above Strength 1.2) cost real texture?
Frozen independent set (indep_data.py: 24 Kodak + 24 Urban100, 256 px), degradations gauss0.9, gauss1.4, taa8,
lanczos70_bicubic, area50_bicubic; images tiled into one 8x6 mosaic per degradation (256 px = 4 regional cells, same
mosaic for every shader), pixel path. Per image: LPIPS, DISTS, detail RMSE, texture_db, g_mid. Matched read-out: per
degradation and source (kodak / urban), metrics interpolated over Strength to the shader-pair's common g_mid points.
usage: python _p20_crossing.py out.json shaderA shaderB"""
import json, sys
from pathlib import Path
import os as _os, native_baselines as _nb
if _os.environ.get("P20_WORK"):  # per-job compile directory: concurrent jobs must not overwrite each other's HLSL
    _nb.WORK = Path(_os.environ["P20_WORK"]).resolve(); _nb.WORK.mkdir(parents=True, exist_ok=True)
import numpy as np, torch
import indep_data as ind
from acuity_gpu import draw as _draw


def draw(*a, **k):  # one retry: gpurun fails transiently when several GPU jobs share the device
    try: return _draw(*a, **k)
    except Exception: return _draw(*a, **k)
from candidate_ref import Controls
from restoration_metrics import ImageMetrics
from _p9_pareto import spec_power
from methods import luma
from common import q8

DEGS = ("gauss0.9", "gauss1.4", "taa8", "lanczos70_bicubic", "area50_bicubic")
SS = (0.8, 1.2, 1.6, 2.0, 2.6, 3.2)


def mosaic(x):  # [48,3,256,256] -> [3,1536,2048]
    return x.reshape(6, 8, 3, 256, 256).permute(2, 0, 3, 1, 4).reshape(3, 1536, 2048)


def unmosaic(y):
    return y.reshape(3, 6, 256, 8, 256).permute(1, 3, 0, 2, 4).reshape(48, 3, 256, 256)


@torch.inference_mode()
def main(out, sa, sb):
    ids, truth = ind.load_truth()
    fam = {n: f for f in ind.FAMILIES for n in ind.FAMILIES[f]}
    m = ImageMetrics("cuda", dists=True); res = json.load(open(out)) if Path(out).exists() else {}
    src = np.array(["urban" if "urban" in str(i).lower() or "img_" in str(i).lower() else "kodak" for i in ids])
    for d in DEGS:
        if f"{d} B S{SS[-1]}" in res: continue
        x = ind.degrade(truth, fam[d], d).cuda()
        pin = spec_power(luma(x)[:, 0], 0.10, 0.30)
        for tag, sh in (("A", sa), ("B", sb)):
            for S in SS:
                y = unmosaic(draw(mosaic(x), Controls(strength=S), compute=False, shader=Path(sh).resolve())[:3])
                y = q8(y.clamp(0, 1)); sc = m.score(y, truth)
                g = (spec_power(luma(y)[:, 0], 0.10, 0.30) / pin).sqrt()
                res[f"{d} {tag} S{S}"] = {k: torch.as_tensor(sc[k]).float().reshape(-1).tolist() for k in ("lpips", "dists", "detail_rmse", "texture_db")}
                res[f"{d} {tag} S{S}"]["g_mid"] = g.reshape(-1).tolist()
        print(d, "done", flush=True)
        res["_src"] = src.tolist(); json.dump(res, open(out, "w"))
    res["_src"] = src.tolist()
    json.dump(res, open(out, "w"))
    summarize(res)


def summarize(res):
    src = np.array(res["_src"])
    for d in DEGS:
        for grp in ("kodak", "urban"):
            sel = src == grp
            curve = {}
            for tag in "AB":
                rows = [(float(np.mean(np.array(res[f"{d} {tag} S{S}"]["g_mid"])[sel])),
                         {k: float(np.mean(np.array(res[f"{d} {tag} S{S}"][k])[sel])) for k in ("lpips", "dists", "detail_rmse", "texture_db")}) for S in SS]
                curve[tag] = rows
            lo = max(curve["A"][0][0], curve["B"][0][0]); hi = min(curve["A"][-1][0], curve["B"][-1][0])
            line = []
            for gt in (1.25, 1.35, 1.45):
                if not lo <= gt <= hi: continue
                v = {tag: {k: np.interp(gt, [r[0] for r in curve[tag]], [r[1][k] for r in curve[tag]]) for k in ("lpips", "dists", "detail_rmse", "texture_db")} for tag in "AB"}
                line.append(f"g{gt}: LP {100 * (v['B']['lpips'] / v['A']['lpips'] - 1):+.2f}% DI {100 * (v['B']['dists'] / v['A']['dists'] - 1):+.2f}% det {v['B']['detail_rmse'] - v['A']['detail_rmse']:+.5f} tex {v['B']['texture_db'] - v['A']['texture_db']:+.3f}")
            print(f"{d:18s} {grp:5s} n{sel.sum():2d} (B vs A) " + " | ".join(line))


if __name__ == "__main__":
    main(*sys.argv[1:4])
