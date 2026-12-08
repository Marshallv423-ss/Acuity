"""Fresh validation of CB j on the remaining QRISP training scenes (pre-registered in research/P17_RESEARCH.md).
Families = archive scene; groups = base scene (qrisp_train_data.GROUPS); "mean" = mean over groups of the group's mean of
family values. Criterion: mean <= -1.0 % (g_mid 1.25), <= -0.5 % (g_grad 1.25), <= +0.3 % (g_mid / g_grad 1.15);
no family above +1.5 % at any target; mean detail RMSE change <= +0.1; g_hf <= +2 %; oor <= +5 % at matched g_mid;
void unless at least 2 of 3 groups have >= 18 accepted tiles.
usage: python _p17cbv_criterion.py out.json result.json "<cand1>,<cand2>" [accept.json]"""
import json, sys
import numpy as np
from _p17fr_criterion import per_family, KEYS
from qrisp_train_data import GROUPS

TK = [f"{k}{t}" for k, t in KEYS]


def grouped(fam, metric):
    g = {}
    for f, v in fam.items(): g.setdefault(GROUPS.get(f, f), []).append(v[metric])
    return {k: float(np.mean(v)) for k, v in g.items()}


def check(pf, c, tiles):
    rel = {k: grouped(pf[c][k], "rel") for k in TK}
    mean = {k: float(np.mean(list(v.values()))) for k, v in rel.items()}
    worst = max(v["rel"] for k in TK for v in pf[c][k].values())
    det = max(float(np.mean(list(grouped(pf[c][k], "d_detail").values()))) for k in TK)
    ghf = max(float(np.mean(list(grouped(pf[c][k], "g_hf").values()))) for k in ("g_mid1.15", "g_mid1.25"))
    oor = max(float(np.mean(list(grouped(pf[c][k], "oor").values()))) for k in ("g_mid1.15", "g_mid1.25"))
    rules = {"g_mid1.25 <= -1.0": mean["g_mid1.25"] <= -1.0, "g_grad1.25 <= -0.5": mean["g_grad1.25"] <= -0.5,
             "g_mid1.15 <= +0.3": mean["g_mid1.15"] <= 0.3, "g_grad1.15 <= +0.3": mean["g_grad1.15"] <= 0.3,
             "no family > +1.5": worst <= 1.5, "detail <= +0.1": det <= 0.1, "g_hf <= +2%": ghf <= 2.0, "oor <= +5%": oor <= 5.0}
    return {"group_rel": rel, "mean": mean, "worst_family": worst, "detail": det, "g_hf": ghf, "oor": oor, "rules": rules, "pass": all(rules.values())}


if __name__ == "__main__":
    out_path, res_path, cands = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
    pf = per_family(res_path, cands)
    tiles = {}  # accepted tiles per group, from the acceptance report (qrisp_train_data.py qrisp_train2)
    for i in json.load(open(sys.argv[4] if len(sys.argv) > 4 else "research/claude_p17cbv_qrisp_train2_accept.json")):
        if i["accepted"]: tiles[GROUPS.get(i["scene"], i["scene"])] = tiles.get(GROUPS.get(i["scene"], i["scene"]), 0) + 1
    void = sum(n >= 18 for n in tiles.values()) < 2
    res = {"tiles_per_group": tiles, "void": void, "per_family": pf, "criterion": {c: check(pf, c, tiles) for c in cands}}
    json.dump(res, open(out_path, "w"), indent=1)
    print("tiles per group", tiles, "VOID" if void else "")
    for c, r in res["criterion"].items():
        print(c, "PASS" if r["pass"] and not void else "FAIL", " ".join(f"{k} {v:+.2f}" for k, v in r["mean"].items()),
              f"| worst family {r['worst_family']:+.2f} detail {r['detail']:+.3f} g_hf {r['g_hf']:+.1f}% oor {r['oor']:+.1f}%")
        for k in TK: print("   ", k, {f: round(v["rel"], 2) for f, v in pf[c][k].items()})
