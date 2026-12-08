"""Framework v2 read-out, evidence lines 1-4 (research/P17_RESEARCH.md, "Goal reset 2026-12-03 (evening)").
Per family and target (g_mid / g_grad 1.15, 1.25): relative LPIPS and DISTS (%) vs P16 ('P15 HQ'), detail RMSE delta,
and at matched g_mid relative g_hf and oor (%). Set mean = mean over its families; pooled = mean of set means;
in-domain = mean of the in-domain sets' means. Strong-point significance: 95% bootstrap over the in-domain families.
usage: python _v2_criterion.py out.json "<cand>" file1.json [file2.json ...]   (files: research/claude_v2_<x>_<set>.json)"""
import json, sys
from pathlib import Path
import numpy as np
from _ng_matched import compare

BASE = "P15 HQ"
KEYS = (("g_mid", 1.15), ("g_grad", 1.15), ("g_mid", 1.25), ("g_grad", 1.25))
IN_DOMAIN = ("qrisp_test", "qrisp_train", "qrisp_train2", "arm_nss", "fh6_dev")
MET = ("lpips", "dists")


def families(path, cand):
    d = json.load(open(path)); out = {}
    for key, t in KEYS:
        for f, byt in compare(d, key, [t], BASE, [cand]).items():
            rows = byt.get(f"{t}", {})
            if BASE not in rows or cand not in rows: continue
            b, r = rows[BASE], rows[cand]
            e = {m: 100 * r["d_" + m] / b[m] for m in MET if "d_" + m in r}
            e["d_detail"] = r["d_detail_rmse"]
            if key == "g_mid": e["g_hf"] = 100 * r["d_g_hf"] / b["g_hf"]; e["oor"] = 100 * r["d_oor"] / max(b["oor"], 1e-9)
            out.setdefault(f"{key}{t}", {})[f] = e
    return out


def boot(v, n=4000, seed=0):
    v = np.asarray(v); rng = np.random.default_rng(seed)
    m = v[rng.integers(0, len(v), (n, len(v)))].mean(1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def main(out, cand, files):
    sets = {Path(f).stem.split("_", 3)[3]: families(f, cand) for f in files}
    tk = [f"{k}{t}" for k, t in KEYS]
    setm = {s: {k: {m: float(np.mean([e[m] for e in fam[k].values()])) for m in MET} for k in tk if k in fam} for s, fam in sets.items()}
    res = {"candidate": cand, "sets": list(sets), "set_means": setm, "targets": {}}
    for k in tk:
        have = [s for s in sets if k in setm[s]]
        ind = [s for s in have if s in IN_DOMAIN]
        r = {"pooled": {m: float(np.mean([setm[s][k][m] for s in have])) for m in MET},
             "in_domain": {m: float(np.mean([setm[s][k][m] for s in ind])) for m in MET},
             "worst_set": {m: max((setm[s][k][m], s) for s in have) for m in MET},
             "in_domain_ci": {m: boot([e[m] for s in ind for e in sets[s][k].values()]) for m in MET},
             "n_sets": len(have), "n_in_domain": len(ind)}
        fam = [e for s in have for e in sets[s][k].values()]
        r["detail"] = float(np.mean([e["d_detail"] for e in fam]))
        if k.startswith("g_mid"): r["g_hf"] = float(np.mean([e["g_hf"] for e in fam])); r["oor"] = float(np.mean([e["oor"] for e in fam]))
        res["targets"][k] = r
    T = res["targets"]
    rules = {
        "1 default: pooled favours (LPIPS, DISTS)": all(T[k]["pooled"][m] < 0 for k in ("g_mid1.15", "g_grad1.15") for m in MET),
        "1 default: in-domain favours (LPIPS, DISTS)": all(T[k]["in_domain"][m] < 0 for k in ("g_mid1.15", "g_grad1.15") for m in MET),
        "1 default: no set > +1.0%": all(T[k]["worst_set"][m][0] <= 1.0 for k in ("g_mid1.15", "g_grad1.15") for m in MET),
        "2 strong: pooled not worse": all(T[k]["pooled"][m] <= 0 for k in ("g_mid1.25", "g_grad1.25") for m in MET),
        "2 strong: in-domain not significantly worse": all(T[k]["in_domain_ci"][m][0] <= 0 for k in ("g_mid1.25", "g_grad1.25") for m in MET),
        "3 oor <= +5%": all(T[k]["oor"] <= 5 for k in ("g_mid1.15", "g_mid1.25")),
        "3 g_hf <= +2%": all(T[k]["g_hf"] <= 2 for k in ("g_mid1.15", "g_mid1.25")),
        "4 detail <= +0.1": all(T[k]["detail"] <= 0.1 for k in tk)}
    res["rules"] = rules; res["lines_1_to_4_pass"] = all(rules.values())
    json.dump(res, open(out, "w"), indent=1)
    print(cand, "sets:", ", ".join(sets))
    for k in tk:
        r = T[k]
        print(f"  {k:10s} pooled LPIPS {r['pooled']['lpips']:+.2f} DISTS {r['pooled']['dists']:+.2f} | in-domain LPIPS {r['in_domain']['lpips']:+.2f} "
              f"[{r['in_domain_ci']['lpips'][0]:+.2f},{r['in_domain_ci']['lpips'][1]:+.2f}] DISTS {r['in_domain']['dists']:+.2f} "
              f"[{r['in_domain_ci']['dists'][0]:+.2f},{r['in_domain_ci']['dists'][1]:+.2f}] | worst {r['worst_set']['lpips'][0]:+.2f} ({r['worst_set']['lpips'][1]}) "
              f"/ {r['worst_set']['dists'][0]:+.2f} ({r['worst_set']['dists'][1]}) | det {r['detail']:+.3f}" + (f" ghf {r['g_hf']:+.1f}% oor {r['oor']:+.1f}%" if "g_hf" in r else ""))
    for s, v in setm.items(): print("   ", f"{s:13s}", " ".join(f"{k}: {v[k]['lpips']:+.2f}/{v[k]['dists']:+.2f}" for k in tk if k in v))
    for n, ok in rules.items(): print("  ", "PASS" if ok else "FAIL", n)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
