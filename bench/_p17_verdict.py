"""Applies the pre-registered P17c acceptance criteria 1-3 (research/P17_RESEARCH.md) to the regression-suite run
(research/claude_p17_final_*.json) -> research/claude_p17_verdict.json. Same rules and family definitions as _ng_verdict.py.
The two components (D r3p2, SPg1.0) are reported for information."""
import json, sys
import numpy as np
# optional: python _p17_verdict.py <file prefix> <out.json> <candidate...>  (P17f: claude_p17f_final research/claude_p17f_verdict.json "P17f HQ")
PREFIX = sys.argv[1] if len(sys.argv) > 1 else "claude_p17_final"
OUT = sys.argv[2] if len(sys.argv) > 2 else "research/claude_p17_verdict.json"
CANDS = tuple(sys.argv[3:]) or ("P17c HQ", "D r3p2", "SPg1.0")
from _ng_matched import compare
REAL = ("test", "fh6_test", "dlss_test", "fresh"); SYN = ("indep",)
out = {}
for cand in CANDS:
    base = "P16 HQ"
    v = {"real": {}, "synthetic": {}}
    for kind, splits in (("real", REAL), ("synthetic", SYN)):
        for sp in splits:
            d = json.load(open(f"research/{PREFIX}_{sp}.json"))
            if sp == "dlss_test":  # one family: the 6 scenes are its clips
                d = {"dlss": {f"{g}#{k}": r for g, items in d.items() for k, r in items.items()}}
            if sp == "fresh": d = {k: val for k, val in d.items() if k != "num_gaussians"}  # band inactive; Clothes = splat dev
            for key in ("g_mid", "g_grad"):
                res = compare(d, key, [1.15, 1.25], base, [cand])
                for fam, byt in res.items():
                    for t, rows in byt.items():
                        if base in rows and cand in rows:
                            b, c = rows[base], rows[cand]
                            v[kind].setdefault(f"{sp}:{fam}", {})[f"{key}{t}"] = {"rel_lpips_pct": 100 * c["d_lpips"] / b["lpips"], "d_lpips": c["d_lpips"],
                                "ci": c["ci_lpips"], "n": c["n"], "d_detail": c["d_detail_rmse"], "ghf_rel_pct": 100 * (c["g_hf"] / b["g_hf"] - 1),
                                "oor_rel_pct": 100 * (c["oor"] / max(b["oor"], 1e-9) - 1)}
    chk = {}
    for key in ("g_mid1.15", "g_mid1.25", "g_grad1.15", "g_grad1.25"):
        rel = [f[key]["rel_lpips_pct"] for f in v["real"].values() if key in f]
        chk[key] = {"mean_rel_pct": float(np.mean(rel)), "worst_family_pct": float(np.max(rel)), "families": len(rel)}
        if key.startswith("g_mid"):
            chk[key]["mean_d_detail"] = float(np.mean([f[key]["d_detail"] for f in v["real"].values() if key in f]))
            chk[key]["mean_ghf_rel_pct"] = float(np.mean([f[key]["ghf_rel_pct"] for f in v["real"].values() if key in f]))
            chk[key]["mean_oor_rel_pct"] = float(np.mean([f[key]["oor_rel_pct"] for f in v["real"].values() if key in f]))
        srel = [f[key]["rel_lpips_pct"] for f in v["synthetic"].values() if key in f]
        chk[key]["synthetic_mean_rel_pct"] = float(np.mean(srel)); chk[key]["synthetic_worst_pct"] = float(np.max(srel))
    c1 = all(chk[k]["mean_rel_pct"] <= -1.0 for k in ("g_mid1.15", "g_mid1.25")) and all(chk[k]["mean_rel_pct"] <= -0.5 for k in ("g_grad1.15", "g_grad1.25")) \
         and all(chk[k]["worst_family_pct"] <= 1.5 for k in chk)
    c2 = all(chk[k]["mean_d_detail"] <= 0.1 and chk[k]["mean_ghf_rel_pct"] <= 2 and chk[k]["mean_oor_rel_pct"] <= 5 for k in ("g_mid1.15", "g_mid1.25"))
    c3 = all(chk[k]["synthetic_mean_rel_pct"] <= 3 and chk[k]["synthetic_worst_pct"] <= 12 for k in chk)
    v["criteria"] = chk; v["pass"] = {"1_real": c1, "2_artefacts": c2, "3_synthetic": c3}
    out[cand] = v
    print(cand, v["pass"])
    for k, c in chk.items(): print(f"  {k}: real mean {c['mean_rel_pct']:+.2f}% worst {c['worst_family_pct']:+.2f}% | synth mean {c['synthetic_mean_rel_pct']:+.2f}% worst {c['synthetic_worst_pct']:+.2f}%"
                                   + (f" | det {c['mean_d_detail']:+.2f} ghf {c['mean_ghf_rel_pct']:+.1f}% oor {c['mean_oor_rel_pct']:+.1f}%" if "mean_d_detail" in c else ""))
    for fam, f in v["real"].items(): print("   ", f"{fam:28s}", " ".join(f"{k}:{x['rel_lpips_pct']:+.1f}%" for k, x in f.items()))
json.dump(out, open(OUT, "w"), indent=1)
