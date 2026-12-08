"""Cycle PS fresh-validation criterion (pre-registered in research/P17_RESEARCH.md) on the union of the new sets.
Per family, at matched g_mid / g_grad 1.15 and 1.25 vs P16 ("P15 HQ" series): relative LPIPS (%), detail RMSE delta,
and at matched g_mid the relative g_hf and oor (%). "Mean" is checked two ways and both must pass: mean of the set
means, and mean over all families pooled.
usage: python _p17fr_criterion.py out.json "<cand1>,<cand2>" file1.json [file2.json ...]"""
import json, sys
import numpy as np
from _ng_matched import compare

KEYS = (("g_mid", 1.15), ("g_mid", 1.25), ("g_grad", 1.15), ("g_grad", 1.25))
BASE = "P15 HQ"


def per_family(path, cands):
    d = json.load(open(path)); out = {}
    for key, t in KEYS:
        for f, byt in compare(d, key, [t], BASE, cands).items():
            rows = byt.get(f"{t}", {})
            if BASE not in rows: continue
            b = rows[BASE]
            for c in cands:
                if c not in rows: continue
                r = rows[c]; e = {"rel": 100 * r["d_lpips"] / b["lpips"], "d_detail": r["d_detail_rmse"], "n": r["n"]}
                if key == "g_mid":
                    e["g_hf"] = 100 * r["d_g_hf"] / b["g_hf"]; e["oor"] = 100 * r["d_oor"] / max(b["oor"], 1e-9)
                out.setdefault(c, {}).setdefault(f"{key}{t}", {})[f] = e
    return out


def check(sets, c):
    tk = [f"{k}{t}" for k, t in KEYS]
    fam = {k: [v for s in sets.values() for v in s[c][k].values()] for k in tk}
    setm = {k: [np.mean([v["rel"] for v in s[c][k].values()]) for s in sets.values()] for k in tk}
    m = {k: (float(np.mean(setm[k])), float(np.mean([v["rel"] for v in fam[k]]))) for k in tk}
    worst = max(v["rel"] for k in tk for v in fam[k])
    det = max(float(np.mean([v["d_detail"] for v in fam[k]])) for k in tk)
    ghf = max(float(np.mean([v["g_hf"] for v in fam[k]])) for k in ("g_mid1.15", "g_mid1.25"))
    oor = max(float(np.mean([v["oor"] for v in fam[k]])) for k in ("g_mid1.15", "g_mid1.25"))
    rules = {"g_mid1.25 <= -1.0": max(m["g_mid1.25"]) <= -1.0, "g_grad1.25 <= -0.5": max(m["g_grad1.25"]) <= -0.5,
             "g_mid1.15 <= +0.3": max(m["g_mid1.15"]) <= 0.3, "g_grad1.15 <= +0.3": max(m["g_grad1.15"]) <= 0.3,
             "no family > +1.5": worst <= 1.5, "detail <= +0.1": det <= 0.1, "g_hf <= +2%": ghf <= 2.0, "oor <= +5%": oor <= 5.0}
    return {"means (set-mean, family-pooled)": m, "worst_family": worst, "max_mean_d_detail": det, "max_mean_g_hf_pct": ghf,
            "max_mean_oor_pct": oor, "rules": rules, "pass": all(rules.values())}


if __name__ == "__main__":
    out_path, cands, files = sys.argv[1], sys.argv[2].split(","), sys.argv[3:]
    sets = {f: per_family(f, cands) for f in files}
    res = {"per_set": sets, "criterion": {c: check(sets, c) for c in cands}}
    json.dump(res, open(out_path, "w"), indent=1)
    for c, r in res["criterion"].items():
        print(c, "PASS" if r["pass"] else "FAIL")
        for k, v in r["means (set-mean, family-pooled)"].items(): print(f"  {k}: {v[0]:+.2f} / {v[1]:+.2f}")
        print(f"  worst family {r['worst_family']:+.2f}  detail {r['max_mean_d_detail']:+.3f}  g_hf {r['max_mean_g_hf_pct']:+.2f}%  oor {r['max_mean_oor_pct']:+.2f}%")
        print("  ", {k: v for k, v in r["rules"].items()})
    for f, s in sets.items():
        for c in cands:
            for k, fam in s.get(c, {}).items(): print(f.split("_fr_")[-1], c, k, {n: round(v["rel"], 2) for n, v in fam.items()})
