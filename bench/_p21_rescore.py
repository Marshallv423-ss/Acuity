"""P21 M1q: B vs A at matched intensity under several intensity measures (g_mid, g_full, g_hi, g_grad) and at equal
Strength, from a _p20_sets.py json that recorded them. Matching points: 25 / 50 / 75% of the overlapping range.
usage: python _p21_rescore.py sets.json"""
import json, sys
import numpy as np
from _p20_sets import SS

d = json.load(open(sys.argv[1]))
for sp, rows in d.items():
    out = []
    for key in ("g_mid", "g_full", "g_hi", "g_grad"):
        cur = {t: (np.array([np.mean(rows[f"{t} S{S}"][key]) for S in SS]), {m: np.array([np.mean(rows[f"{t} S{S}"][m]) for S in SS]) for m in ("lpips", "dists")}) for t in "AB"}
        lo = max(cur["A"][0][0], cur["B"][0][0]); hi = min(cur["A"][0][-1], cur["B"][0][-1])
        if lo >= hi: out.append(f"{key}: no overlap"); continue
        vals = []
        for q in (0.25, 0.5, 0.75):
            g = lo + q * (hi - lo)
            v = {t: {m: np.interp(g, cur[t][0], cur[t][1][m]) for m in ("lpips", "dists")} for t in "AB"}
            vals.append(f"{100 * (v['B']['lpips'] / v['A']['lpips'] - 1):+.2f}/{100 * (v['B']['dists'] / v['A']['dists'] - 1):+.2f}")
        out.append(f"{key} " + " ".join(vals))
    eq = " ".join(f"{100 * (np.mean(rows[f'B S{S}']['lpips']) / np.mean(rows[f'A S{S}']['lpips']) - 1):+.2f}" for S in SS)
    print(f"{sp:13s} LP/DI % | " + " | ".join(out) + f" | equal S LP: {eq}")
