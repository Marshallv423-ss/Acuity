"""Matched-intensity summary for _p9_pareto JSON: per family, interpolate metrics of each method series at target g_mid.
Usage: python _matched.py <json> <g targets comma> <series prefixes...>  (series = rows whose name minus the trailing ' S..'/' s..'/' a..' token)"""
import json, re, sys
import numpy as np
d = json.load(open(sys.argv[1])); targets = [float(t) for t in sys.argv[2].split(",")]; pre = sys.argv[3:]
for fam, rows in d.items():
    print("==", fam)
    series = {}
    for name, r in rows.items():
        base = re.sub(r" [Ssa][\d.]+$", "", name)
        if any(base.startswith(p) for p in pre): series.setdefault(base, []).append(r)
    for base, rr in sorted(series.items()):
        rr = sorted(rr, key=lambda r: r["g_mid"]); g = np.array([r["g_mid"] for r in rr])
        out = []
        for t in targets:
            if g[0] - 1e-3 <= t <= g[-1] + 1e-3:
                f = lambda k: np.interp(t, g, [r[k] for r in rr])
                out.append(f"g{t}: lp {f('lpips'):.4f} det {f('detail_rmse'):.2f} ghf {f('g_hf'):.3f} oor {f('oor'):.2f}")
            else: out.append(f"g{t}: (range {g[0]:.3f}-{g[-1]:.3f})")
        print(f"  {base:16s} " + " | ".join(out))
