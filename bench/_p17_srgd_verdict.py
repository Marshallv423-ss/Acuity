"""Applies the pre-registered SRGD criteria (research/P17_RESEARCH.md, "Pre-registered fresh-data check on SRGD") to
research/claude_p17f_srgd_test.json -> research/claude_p17f_srgd_verdict.json. Each scene is one family; the thresholds
are criteria 1-2 of the P17c rules, computed as in _p17_verdict.py."""
import json, sys
import numpy as np
from _ng_matched import compare
# optional: python _p17_srgd_verdict.py <results.json> <out.json> <candidate> [max mean %] (held-out P17h check: mean <= +0.5%)
IN = sys.argv[1] if len(sys.argv) > 1 else "research/claude_p17f_srgd_test.json"
OUT = sys.argv[2] if len(sys.argv) > 2 else "research/claude_p17f_srgd_verdict.json"
cand = sys.argv[3] if len(sys.argv) > 3 else "P17f HQ"
MID, GRAD = (float(sys.argv[4]),) * 2 if len(sys.argv) > 4 else (-1.0, -0.5)
d = json.load(open(IN))
base = "P16 HQ"
fam = {}
for key in ("g_mid", "g_grad"):
    for f, byt in compare(d, key, [1.15, 1.25], base, [cand]).items():
        for t, rows in byt.items():
            if base in rows and cand in rows:
                b, c = rows[base], rows[cand]
                fam.setdefault(f, {})[f"{key}{t}"] = {"rel_lpips_pct": 100 * c["d_lpips"] / b["lpips"], "d_lpips": c["d_lpips"], "n": c["n"],
                    "d_detail": c["d_detail_rmse"], "ghf_rel_pct": 100 * (c["g_hf"] / b["g_hf"] - 1),
                    "oor_rel_pct": 100 * (c["oor"] / max(b["oor"], 1e-9) - 1)}
chk = {}
for key in ("g_mid1.15", "g_mid1.25", "g_grad1.15", "g_grad1.25"):
    rel = [f[key]["rel_lpips_pct"] for f in fam.values() if key in f]
    chk[key] = {"mean_rel_pct": float(np.mean(rel)), "worst_family_pct": float(np.max(rel)), "families": len(rel)}
    if key.startswith("g_mid"):
        for m, k in (("mean_d_detail", "d_detail"), ("mean_ghf_rel_pct", "ghf_rel_pct"), ("mean_oor_rel_pct", "oor_rel_pct")):
            chk[key][m] = float(np.mean([f[key][k] for f in fam.values() if key in f]))
complete = all(chk[k]["families"] == 4 for k in chk)
mid_complete = all(chk[k]["families"] == 4 for k in ("g_mid1.15", "g_mid1.25"))
c1 = complete and all(chk[k]["mean_rel_pct"] <= -1.0 for k in ("g_mid1.15", "g_mid1.25")) \
     and all(chk[k]["mean_rel_pct"] <= -0.5 for k in ("g_grad1.15", "g_grad1.25")) and all(chk[k]["worst_family_pct"] <= 1.5 for k in chk)
c2 = mid_complete and all(chk[k]["mean_d_detail"] <= 0.1 and chk[k]["mean_ghf_rel_pct"] <= 2 and chk[k]["mean_oor_rel_pct"] <= 5 for k in ("g_mid1.15", "g_mid1.25"))
out = {"families": fam, "criteria": chk, "complete": complete, "g_mid_complete": mid_complete, "pass": {"lpips": c1, "detail_ghf_oor": c2}}
print(out["pass"], "complete" if complete else "INCOMPLETE (a target was not reached in some scene)")
for k, c in chk.items():
    print(f"  {k}: mean {c['mean_rel_pct']:+.2f}% worst {c['worst_family_pct']:+.2f}% ({c['families']} scenes)"
          + (f" | det {c['mean_d_detail']:+.2f} ghf {c['mean_ghf_rel_pct']:+.1f}% oor {c['mean_oor_rel_pct']:+.1f}%" if "mean_d_detail" in c else ""))
for f, x in fam.items(): print("   ", f"{f:22s}", " ".join(f"{k}:{v['rel_lpips_pct']:+.1f}%" for k, v in x.items()))
json.dump(out, open(OUT, "w"), indent=1)
