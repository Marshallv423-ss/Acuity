"""Competitor comparison at matched intensity: each competitor setting is a single point per clip, so P16 HQ and
P17c HQ are interpolated on their Strength curves at that point's own g_mid (and g_grad) for the same clip, and LPIPS
is compared. Mean over the clips where both curves reach the point. Real-render regression suites.
Usage: python _p17_comp.py -> research/claude_p17_competitors.json"""
import json, re
import numpy as np
from _ng_matched import interp

COMP = ("AMD CAS", "RCAS", "NIS", "LumaSharpen", "AdaptiveSharpen", "USM1.0")
SUITES = ("test", "fh6_test", "dlss_test", "fresh")
out = {}
for key in ("g_mid", "g_grad"):
    acc = {}
    for sp in SUITES:
        d = json.load(open(f"research/claude_p17_final_{sp}.json"))
        for fam, items in d.items():
            if fam == "num_gaussians": continue  # band term inactive; splat material
            for item, rows in items.items():
                curves = {s: [r for n, r in rows.items() if re.sub(r" S[\d.]+$", "", n) == s] for s in ("P16 HQ", "P17c HQ")}
                for name, r in rows.items():
                    if not name.startswith(COMP): continue
                    a, b = interp(curves["P16 HQ"], key, r[key]), interp(curves["P17c HQ"], key, r[key])
                    if a is None or b is None: continue
                    acc.setdefault(name, []).append((r["lpips"], a["lpips"], b["lpips"], r[key], r["oor"], b["oor"]))
    res = {}
    for name, v in sorted(acc.items()):
        v = np.array(v)
        res[name] = {"n": len(v), "intensity": float(v[:, 3].mean()), "lpips": float(v[:, 0].mean()), "p16": float(v[:, 1].mean()),
                     "p17c": float(v[:, 2].mean()), "comp_vs_p17c_pct": float(100 * np.mean((v[:, 0] - v[:, 2]) / v[:, 2])),
                     "p16_vs_p17c_pct": float(100 * np.mean((v[:, 1] - v[:, 2]) / v[:, 2])), "comp_wins": int((v[:, 0] < v[:, 2]).sum())}
        r = res[name]
        print(f"{key:6s} {name:20s} n{r['n']:3d} {key}={r['intensity']:.3f}  competitor {r['comp_vs_p17c_pct']:+6.1f}% vs P17c (wins {r['comp_wins']}/{r['n']})  P16 {r['p16_vs_p17c_pct']:+5.1f}% vs P17c")
    out[key] = res
json.dump(out, open("research/claude_p17_competitors.json", "w"), indent=1)
