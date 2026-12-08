"""Generic pre-registered screen read-out (cycle LL onward): per set and candidate, mean over families of relative LPIPS vs
P16 at matched g_mid / g_grad 1.15 / 1.25; selection = lowest worst-set mean over the four targets (ties: lower mean);
advance rule = mean of set means <= -1.0 (g_mid) / <= -0.5 (g_grad), no set mean > +0.5 at any target, leave-one-set-out
mean <= -0.5 at g_mid 1.25, mean detail RMSE change <= +0.1, g_hf <= +2 %, oor <= +5 % at matched g_mid.
usage: python _p17_cycle_rule.py out.json "<cand1>,<cand2>,..." file1.json [file2.json ...]"""
import json, sys
from pathlib import Path
import numpy as np
from _p17fr_criterion import per_family, KEYS

TK = [f"{k}{t}" for k, t in KEYS]


def set_means(sets, c):
    # nan = target not reached on that set (counts as a failure of the "no set > +0.5" rule)
    return {f: {k: float(np.mean([v["rel"] for v in s[c][k].values()])) if s[c].get(k) else float("nan") for k in TK} for f, s in sets.items() if c in s}


def pick(sets, cands):
    def key(c):
        sm = set_means(sets, c); per_set = [np.mean(list(v.values())) for v in sm.values()]
        per_set = [np.inf if np.isnan(x) else x for x in per_set]
        return (round(max(per_set), 6), float(np.mean(per_set)))
    return min(cands, key=key)


def rule(sets, c):
    sm = set_means(sets, c)
    mean = {k: float(np.nanmean([v[k] for v in sm.values()])) for k in TK}
    worst = {k: max(np.inf if np.isnan(v[k]) else v[k] for v in sm.values()) for k in TK}
    fam = lambda k, m: [v[m] for s in sets.values() for v in s[c].get(k, {}).values()]
    det = max(float(np.mean(fam(k, "d_detail"))) for k in TK)
    ghf = max(float(np.mean(fam(k, "g_hf"))) for k in ("g_mid1.15", "g_mid1.25"))
    oor = max(float(np.mean(fam(k, "oor"))) for k in ("g_mid1.15", "g_mid1.25"))
    return {"mean": mean, "worst_set": worst, "detail": det, "g_hf": ghf, "oor": oor,
            "rules": {"g_mid <= -1.0": max(mean["g_mid1.15"], mean["g_mid1.25"]) <= -1.0,
                      "g_grad <= -0.5": max(mean["g_grad1.15"], mean["g_grad1.25"]) <= -0.5,
                      "no set > +0.5": max(worst.values()) <= 0.5, "detail <= +0.1": det <= 0.1, "g_hf <= +2%": ghf <= 2.0, "oor <= +5%": oor <= 5.0}}


if __name__ == "__main__":
    out_path, cands, files = sys.argv[1], sys.argv[2].split(","), sys.argv[3:]
    sets = {Path(f).stem.split("_", 3)[3]: per_family(f, cands) for f in files}
    sets = {k: v for k, v in sets.items() if all(c in v for c in cands)}
    res = {"sets": list(sets), "per_candidate": {c: rule(sets, c) for c in cands}, "set_means": {c: set_means(sets, c) for c in cands}}
    sel = pick(sets, cands); res["selected"] = sel
    loso = {}
    for f in sets:
        rest = {k: v for k, v in sets.items() if k != f}; s = pick(rest, cands)
        loso[f] = {"pick": s, "g_mid1.25": set_means({f: sets[f]}, s)[f]["g_mid1.25"]}
    res["loso"] = loso; res["loso_mean_g_mid1.25"] = float(np.mean([v["g_mid1.25"] for v in loso.values()]))
    r = res["per_candidate"][sel]; r["rules"]["loso <= -0.5"] = res["loso_mean_g_mid1.25"] <= -0.5
    res["advance"] = all(r["rules"].values())
    json.dump(res, open(out_path, "w"), indent=1)
    print("sets:", ", ".join(sets))
    for c in cands:
        p = res["per_candidate"][c]
        print(f"{c:16s} mean " + " / ".join(f"{p['mean'][k]:+.2f}" for k in TK) + "  worst " + " / ".join(f"{p['worst_set'][k]:+.2f}" for k in TK)
              + f"  det {p['detail']:+.3f} ghf {p['g_hf']:+.1f}% oor {p['oor']:+.1f}%")
    for c in cands: print(f"  {c:16s}", {f: round(float(np.mean(list(v.values()))), 2) for f, v in res["set_means"][c].items()})
    print("selected:", sel, "LOSO g_mid1.25 mean", round(res["loso_mean_g_mid1.25"], 2), {f: v["pick"] for f, v in loso.items()})
    print("advance:", res["advance"], r["rules"])
