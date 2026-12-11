"""P20 matched-intensity A/B on the evaluation sets (_p9_pareto.data splits): per tile (at most N per set), pixel path,
Strength grid; per set, LPIPS / DISTS / detail RMSE interpolated over Strength to common g_mid points (set means).
usage: python _p20_sets.py out.json shaderA shaderB split [split ...]   (env P20_TILES, default 16; resumes per split)"""
import json, os, sys
from pathlib import Path
import numpy as np, torch
import os as _os, native_baselines as _nb
if _os.environ.get("P20_WORK"):
    _nb.WORK = Path(_os.environ["P20_WORK"]).resolve(); _nb.WORK.mkdir(parents=True, exist_ok=True)
from _p9_pareto import data, spec_power
from acuity_gpu import draw as _draw
from candidate_ref import Controls
from restoration_metrics import ImageMetrics
from methods import luma
from common import q8

SS = (0.8, 1.2, 1.6, 2.0, 2.6, 3.2)
KEYS = ("lpips", "dists", "detail_rmse", "out_of_range")


def draw(*a, **k):
    try: return _draw(*a, **k)
    except Exception: return _draw(*a, **k)


@torch.inference_mode()
def main(out, sa, sb, splits):
    N = int(os.environ.get("P20_TILES", "16"))
    m = ImageMetrics("cuda", dists=True); res = json.load(open(out)) if Path(out).exists() else {}
    for split in splits:
        if split in res: continue
        rows = {f"{t} S{S}": {k: [] for k in KEYS + ("g_mid", "g_full", "g_hi", "g_grad")} for t in "AB" for S in SS}; n = 0
        for grp, x, ref in data(split):
            for i in range(x.shape[0]):
                if n >= N: break
                n += 1; xi, ri = x[i], ref[i]; pin = spec_power(luma(xi[None])[:, 0], 0.10, 0.30)
                for t, sh in (("A", sa), ("B", sb)):
                    for S in SS:
                        y = q8(draw(xi, Controls(strength=S), fast=bool(int(os.environ.get("P20_FAST", "0"))), compute=False, shader=Path(sh).resolve())[:3].clamp(0, 1)[None])
                        sc = m.score(y, ri[None]); r = rows[f"{t} S{S}"]
                        for k in KEYS: r[k].append(float(torch.as_tensor(sc[k]).float().mean()))
                        r["g_mid"].append(float((spec_power(luma(y)[:, 0], 0.10, 0.30) / pin).sqrt().mean()))
                        ly, lx = luma(y)[:, 0], luma(xi[None])[:, 0]  # P21 M1q re-score: band-neutral intensity measures
                        r["g_full"].append(float((spec_power(ly, 0.03, 0.75) / spec_power(lx, 0.03, 0.75)).sqrt().mean()))
                        r["g_hi"].append(float((spec_power(ly, 0.30, 0.75) / spec_power(lx, 0.30, 0.75)).sqrt().mean()))
                        gr = lambda a: ((a[..., 1:, :] - a[..., :-1, :]).square().mean() + (a[..., :, 1:] - a[..., :, :-1]).square().mean()).sqrt()
                        r["g_grad"].append(float(gr(ly) / gr(lx)))
            if n >= N: break
        res[split] = rows; json.dump(res, open(out, "w")); report(split, rows)


def report(split, rows):
    cur = {t: [(np.mean(rows[f"{t} S{S}"][os.environ.get("P20_GKEY", "g_mid")]), {k: np.mean(rows[f"{t} S{S}"][k]) for k in KEYS if k in rows[f"{t} S{S}"]}) for S in SS] for t in "AB"}
    lo = max(cur["A"][0][0], cur["B"][0][0]); hi = min(cur["A"][-1][0], cur["B"][-1][0]); out = []
    for g in (1.15, 1.25, 1.35, 1.45):
        if not lo <= g <= hi: continue
        v = {t: {k: np.interp(g, [r[0] for r in cur[t]], [r[1][k] for r in cur[t]]) for k in KEYS if k in cur[t][0][1]} for t in "AB"}
        out.append(f"g{g}: LP {100 * (v['B']['lpips'] / v['A']['lpips'] - 1):+.2f}% DI {100 * (v['B']['dists'] / v['A']['dists'] - 1):+.2f}% det {v['B']['detail_rmse'] - v['A']['detail_rmse']:+.4f} oor {100 * (v['B'].get('out_of_range', 0) / max(v['A'].get('out_of_range', 0), 1e-9) - 1):+.1f}%")
    print(f"{split:14s} n{len(rows['A S0.8']['lpips']):2d} (B vs A) " + " | ".join(out), flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "--report":
        for k, v in json.load(open(a[1])).items(): report(k, v)
    else: main(a[0], a[1], a[2], a[3:])
