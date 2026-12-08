"""Applies the pre-registered QRISP criteria (research/P17_RESEARCH.md, "Pre-registered fresh-data run: P17h vs P16 on
QRISP"; written before the data existed) to research/claude_p17h_qrisp.json -> research/claude_p17h_qrisp_verdict.json.
Only families that passed the domain gate in research/claude_qrisp_acceptance.json count; at least 4 are required.
Criterion 1 (relative LPIPS vs P16 at matched intensity, over families):
  mean <= -1.0% at g_mid 1.15 and 1.25, mean <= -0.5% at g_grad 1.15 and 1.25,
  no family above +1.5% at any of the four targets, and no mean above +0.5% at any target.
Criterion 2 (mean over families at matched g_mid 1.15 and 1.25): detail RMSE <= +0.1, g_hf <= +2%, oor <= +5%.
A target a family cannot reach is reported; the run is then 'incomplete' for that target (as in _p17_srgd_verdict.py)."""
import json
import numpy as np
from _ng_matched import compare

IN, ACC, OUT = "research/claude_p17h_qrisp.json", "research/claude_qrisp_acceptance.json", "research/claude_p17h_qrisp_verdict.json"
base, cand, info = "P16 HQ", "P17h HQ", ["P17f HQ", "USM1.0"]
acc = json.load(open(ACC))
gated = {f for f, g in acc["gate"].items() if g["pass"]}
d = json.load(open(IN))
fam = {}
for key in ("g_mid", "g_grad"):
    for f, byt in compare(d, key, [1.15, 1.25], base, [cand] + info).items():
        for t, rows in byt.items():
            for c in [cand] + info:
                if base in rows and c in rows:
                    b, x = rows[base], rows[c]
                    fam.setdefault(c, {}).setdefault(f, {})[f"{key}{t}"] = {
                        "rel_lpips_pct": 100 * x["d_lpips"] / b["lpips"], "d_detail": x["d_detail_rmse"],
                        "ghf_rel_pct": 100 * (x["g_hf"] / b["g_hf"] - 1), "oor_rel_pct": 100 * (x["oor"] / max(b["oor"], 1e-9) - 1)}
P = {f: v for f, v in fam[cand].items() if f in gated}
keys = ("g_mid1.15", "g_mid1.25", "g_grad1.15", "g_grad1.25")
chk = {}
for k in keys:
    rel = [v[k]["rel_lpips_pct"] for v in P.values() if k in v]
    chk[k] = {"families": len(rel), "mean_rel_pct": float(np.mean(rel)) if rel else None, "worst_family_pct": float(np.max(rel)) if rel else None}
    if k.startswith("g_mid") and rel:
        for m, kk in (("mean_d_detail", "d_detail"), ("mean_ghf_rel_pct", "ghf_rel_pct"), ("mean_oor_rel_pct", "oor_rel_pct")):
            chk[k][m] = float(np.mean([v[k][kk] for v in P.values() if k in v]))
n = len(P)
complete = all(chk[k]["families"] == n for k in keys)
enough = n >= 4
lim = {"g_mid1.15": -1.0, "g_mid1.25": -1.0, "g_grad1.15": -0.5, "g_grad1.25": -0.5}
c1 = enough and all(chk[k]["families"] > 0 and chk[k]["mean_rel_pct"] <= lim[k] and chk[k]["worst_family_pct"] <= 1.5
                    and chk[k]["mean_rel_pct"] <= 0.5 for k in keys)
c2 = enough and all(chk[k]["families"] > 0 and chk[k]["mean_d_detail"] <= 0.1 and chk[k]["mean_ghf_rel_pct"] <= 2
                    and chk[k]["mean_oor_rel_pct"] <= 5 for k in ("g_mid1.15", "g_mid1.25"))
out = {"gated_families": sorted(gated), "families_counted": n, "enough_families": enough, "complete": complete,
       "criteria": chk, "pass": {"lpips": c1, "detail_ghf_oor": c2},
       "verdict": "Supported" if c1 and c2 else "Not supported", "per_family": fam}
print("families counted:", n, sorted(P), "| complete" if complete else "| INCOMPLETE")
for k, c in chk.items():
    print(f"  {k}: mean {c['mean_rel_pct']:+.2f}% worst {c['worst_family_pct']:+.2f}% ({c['families']})"
          + (f" | det {c['mean_d_detail']:+.3f} ghf {c['mean_ghf_rel_pct']:+.1f}% oor {c['mean_oor_rel_pct']:+.1f}%" if "mean_d_detail" in c else ""))
for c, ff in fam.items():
    for f, v in ff.items():
        print(f"   {c:8s} {f:24s}", " ".join(f"{k}:{x['rel_lpips_pct']:+.1f}%" for k, x in v.items()), "" if f in gated else "(gate failed)")
print(out["pass"], out["verdict"])
json.dump(out, open(OUT, "w"), indent=1)
