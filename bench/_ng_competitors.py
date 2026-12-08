"""Held-out competitor table: for every competitor setting and family, P15 HQ / NG1 HQ / B1n HQ LPIPS interpolated at that
setting's own g_mid (family means). -> research/claude_ng_competitors.json"""
import json, re
import numpy as np
SPL = ("test", "fh6_test", "dlss_test", "fresh", "indep")
out = {}
for sp in SPL:
    d = json.load(open(f"research/claude_ng_final_{sp}.json"))
    if sp == "dlss_test": d = {"dlss": {k: r for g, it in d.items() for k, r in it.items()}}
    for fam, items in d.items():
        names = next(iter(items.values())).keys()
        mean = {n: {k: float(np.mean([items[i][n][k] for i in items])) for k in ("g_mid", "lpips", "detail_rmse", "g_hf", "oor")} for n in names}
        ser = lambda p: sorted([v for n, v in mean.items() if re.sub(r" S[\d.]+$", "", n) == p], key=lambda v: v["g_mid"])
        rows = {}
        for n, v in mean.items():
            if n.startswith(("P15", "NG1", "B1n", "Input")): continue
            r = {"g_mid": v["g_mid"], "lpips": v["lpips"], "detail": v["detail_rmse"], "g_hf": v["g_hf"]}
            for p in ("P15 HQ", "NG1 HQ", "B1n HQ"):
                s = ser(p); g = [x["g_mid"] for x in s]
                if g[0] <= v["g_mid"] <= g[-1]:
                    r[p] = float(np.interp(v["g_mid"], g, [x["lpips"] for x in s]))
            rows[n] = r
        out[f"{sp}:{fam}"] = rows
json.dump(out, open("research/claude_ng_competitors.json", "w"), indent=0)
wins = {p: [0, 0] for p in ("P15 HQ", "NG1 HQ", "B1n HQ")}
for fam, rows in out.items():
    line = f"{fam[:22]:22s}"
    for n, r in rows.items():
        for p in wins:
            if p in r: wins[p][0] += r[p] < r["lpips"]; wins[p][1] += 1
        if "P15 HQ" in r and n.split()[0] in ("USM1.0", "AMD", "RCAS", "NIS", "LumaSharpen", "AdaptiveSharpen") and abs(r["g_mid"] - 1.15) < 0.12:
            line += f" | {n} g{r['g_mid']:.2f} {r['lpips']:.4f}/P15 {r['P15 HQ']:.4f}"
    print(line[:400])
print({p: f"{w}/{t} competitor points where it has lower LPIPS at the same g_mid" for p, (w, t) in wins.items()})
