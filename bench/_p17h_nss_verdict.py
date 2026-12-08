"""Applies the pre-registered Arm NSS criteria (research/P17_RESEARCH.md, "Pre-registered fresh-data run: P17h vs P16 on
Arm NSS output") to research/claude_p17h_arm_nss.json -> research/claude_p17h_arm_nss_verdict.json.
Also records the domain gate (median regional m of the NSS output, must be <= 1.1) and the tile acceptance of
arm_data.load_nss; both are input-only measurements, no method runs here.
One scene = one family, so "none of the four above +0.5%" is a per-target check on that scene."""
import json
import numpy as np
import torch
import arm_data
import candidate_ref as cr
from _ng_matched import compare

IN, OUT = "research/claude_p17h_arm_nss.json", "research/claude_p17h_arm_nss_verdict.json"
base, cands = "P16 HQ", ["P17h HQ", "P17f HQ", "USM1.0"]

info = []
ms = []
for _, d, _ in arm_data.load_nss(info=info):
    for x in d:
        ms.append(cr.regional(x[None].cuda(), 1)[0].flatten().cpu())
m = torch.cat(ms)
gate = {"median_m": float(m.median()), "p10_m": float(m.quantile(.1)), "p90_m": float(m.quantile(.9)), "limit": 1.1}
gate["pass"] = gate["median_m"] <= gate["limit"]
acc = {"tiles": len(info), "accepted": sum(i["accepted"] for i in info), "rejected": [i for i in info if not i["accepted"]]}

d = json.load(open(IN))
rows = {}
for key in ("g_mid", "g_grad"):
    for f, byt in compare(d, key, [1.15, 1.25], base, cands).items():
        for t, r in byt.items():
            for c in cands:
                if base in r and c in r:
                    b, x = r[base], r[c]
                    rows.setdefault(c, {})[f"{key}{t}"] = {"rel_lpips_pct": 100 * x["d_lpips"] / b["lpips"], "d_detail": x["d_detail_rmse"],
                        "ghf_rel_pct": 100 * (x["g_hf"] / b["g_hf"] - 1), "oor_rel_pct": 100 * (x["oor"] / max(b["oor"], 1e-9) - 1)}
p = rows["P17h HQ"]
keys = ("g_mid1.15", "g_mid1.25", "g_grad1.15", "g_grad1.25")
complete = all(k in p for k in keys)
mean4 = float(np.mean([p[k]["rel_lpips_pct"] for k in keys if k in p]))
c1 = complete and mean4 <= -1.0 and all(p[k]["rel_lpips_pct"] <= 0.5 for k in keys)
c2 = all(p[k]["d_detail"] <= 0.1 and p[k]["ghf_rel_pct"] <= 2 and p[k]["oor_rel_pct"] <= 5 for k in ("g_mid1.15", "g_mid1.25"))
out = {"domain_gate": gate, "tile_acceptance": acc, "vs_p16": rows, "complete": complete, "mean_rel_lpips_pct_4": mean4,
       "pass": {"lpips": c1, "detail_ghf_oor": c2}, "verdict": "Supported" if c1 and c2 else "Not supported"}
print("gate", gate, "| tiles", acc["accepted"], "/", acc["tiles"])
for c, r in rows.items():
    print(f"  {c:8s}", " ".join(f"{k}:{v['rel_lpips_pct']:+.2f}%" for k, v in r.items()))
for k in ("g_mid1.15", "g_mid1.25"):
    print(f"  P17h {k}: det {p[k]['d_detail']:+.3f} ghf {p[k]['ghf_rel_pct']:+.1f}% oor {p[k]['oor_rel_pct']:+.1f}%")
print("mean of 4", f"{mean4:+.2f}%", out["pass"], out["verdict"])
json.dump(out, open(OUT, "w"), indent=1)
