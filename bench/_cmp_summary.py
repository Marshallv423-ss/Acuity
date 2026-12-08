"""Competitor benchmark read-out (P17_RESEARCH.md, pre-registered 2026-12-07): per v2 set and matched-intensity target
(g_mid / g_grad 1.15 and 1.25), every series interpolated per clip to the target (_ng_matched.compare, baseline P17 HQ);
LPIPS and DISTS relative to P17 (%), detail RMSE and oor/g_hf differences. Pooled = mean of per-set relative values over
the sets where the series reaches the target; "does not reach" when it reaches on no clip of a set.
usage: python _cmp_summary.py out.json"""
import json, sys
from pathlib import Path
import numpy as np
from _ng_matched import compare

SETS = ("fh6_dev", "qrisp_test", "qrisp_train", "qrisp_train2", "arm_nss", "dev", "val", "splat_dev", "srgd_test",
        "gameir_train", "gameir_test", "bsds_val")
BASE, SER = "P17 HQ", ["P15 HQ", "ReShade CAS", "LumaSharpen", "AdaptiveSharpen"]  # P15 HQ rows = P16 HQ (mirror)
R = Path(__file__).resolve().parent / "research"


def main(out):
    doc = {}
    for key in ("g_mid", "g_grad"):
        for t in (1.15, 1.25):
            per = {s: {} for s in SER}
            for name in SETS:
                f = R / f"claude_v2_cmp_{name}.json"
                if not f.exists(): continue
                d = json.load(open(f))
                res = compare(d, key, [t], BASE, SER, boot=200)
                for s in SER:
                    rel_l, rel_d, n, det, oor, ghf = [], [], 0, [], [], []
                    for fam, byt in res.items():
                        rows = byt.get(f"{t}", {}); r, b = rows.get(s), rows.get(BASE)
                        if not r or not b: continue
                        w = r["n"]; n += w
                        rel_l.append((w, r["d_lpips"] / (r["lpips"] - r["d_lpips"])))
                        if "dists" in r: rel_d.append((w, r["d_dists"] / (r["dists"] - r["d_dists"])))
                        det.append((w, r["d_detail_rmse"])); oor.append((w, r["d_oor"])); ghf.append((w, r["g_hf"] / b["g_hf"]))
                    wm = lambda xs: float(sum(w * x for w, x in xs) / sum(w for w, _ in xs)) if xs else None
                    per[s][name] = None if n == 0 else {"n": n, "lpips_rel": wm(rel_l), "dists_rel": wm(rel_d), "d_detail_rmse": wm(det),
                                                         "d_oor": wm(oor), "g_hf_ratio": wm(ghf)}
            k = f"{key} {t}"; doc[k] = {}
            for s in SER:
                ok = {n: v for n, v in per[s].items() if v}
                pl = float(np.mean([v["lpips_rel"] for v in ok.values()])) if ok else None
                pdi = float(np.mean([v["dists_rel"] for v in ok.values() if v["dists_rel"] is not None])) if ok else None
                worse_l = sum(v["lpips_rel"] > 0 for v in ok.values()); worse_d = sum((v["dists_rel"] or 0) > 0 for v in ok.values())
                verdict = ("P17 better" if pl is not None and pl > 0 and pdi > 0 and worse_l > len(ok) / 2 and worse_d > len(ok) / 2
                           else "P17 worse" if pl is not None and pl < 0 and pdi < 0 and worse_l < len(ok) / 2 and worse_d < len(ok) / 2
                           else "mixed" if ok else "does not reach")
                doc[k][s] = {"pooled_lpips_rel": pl, "pooled_dists_rel": pdi, "sets_reached": len(ok), "sets_lpips_worse_than_p17": worse_l,
                             "sets_dists_worse_than_p17": worse_d, "not_reached": [n for n, v in per[s].items() if v is None], "verdict": verdict,
                             "per_set": per[s]}
                if ok:
                    print(f"{k:12s} {s:16s} LPIPS {100 * pl:+6.1f}% DISTS {100 * pdi:+6.1f}% (worse than P17 on {worse_l}/{worse_d} of {len(ok)} sets)"
                          f" det {np.mean([v['d_detail_rmse'] for v in ok.values()]):+.2f} hf x{np.mean([v['g_hf_ratio'] for v in ok.values()]):.2f}"
                          f" -> {verdict}" + (f"; not reached: {', '.join(doc[k][s]['not_reached'])}" if doc[k][s]["not_reached"] else ""))
                else:
                    print(f"{k:12s} {s:16s} does not reach")
    Path(out).write_text(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
