"""IS1 (pre-registered in P17_RESEARCH.md): per-frame choice P16 vs IT2 from an input statistic, leave one set out.
Features per family (input only): h = sqrt(P(0.40-0.50) / P(0.10-0.30)) of luma, m = mean regional softness.
-> research/claude_p17is_select.json"""
import json, os
import numpy as np, torch
import candidate_ref as cr
import ng_proto as ng
from _p9_pareto import data, spec_power
from methods import luma

SPLITS = ("qrisp_test", "arm_nss", "val", "dev", "fh6_dev", "bsds_val", "splat_dev", "srgd_test", "gameir_test")
KEYS = ("g_mid1.15", "g_mid1.25", "g_grad1.15", "g_grad1.25")
FEAT = "research/claude_p17is_features.json"


@torch.inference_mode()
def features():
    if os.path.exists(FEAT): return json.load(open(FEAT))
    out = {}; cr.BAND = ng.SHIP_BAND
    for sp in SPLITS:
        acc = {}
        for grp, x, r in data(sp):
            l = luma(x[:, :3])[:, 0]
            h = (spec_power(l, .4, .5) / spec_power(l, .1, .3)).sqrt()
            m = torch.stack([cr.regional(x[i:i + 1], 1)[0].mean() for i in range(x.shape[0])])
            a = acc.setdefault(grp, [[], []]); a[0] += h.tolist(); a[1] += m.tolist()
        out[sp] = {g: {"h": float(np.mean(v[0])), "m": float(np.mean(v[1]))} for g, v in acc.items()}
        print(sp, {g: (round(v["h"], 3), round(v["m"], 3)) for g, v in out[sp].items()}, flush=True)
    json.dump(out, open(FEAT, "w"), indent=1); return out


def main():
    F = features(); ev = json.load(open("research/claude_p17t_evidence_it1.json"))
    rows = []  # (set, family, feats, {key: rel})
    for sp in SPLITS:
        r = ev[sp]["IT2"]
        for fam in F[sp]:
            rel = {k: r[k][fam]["rel"] for k in KEYS if k in r and fam in r[k]}
            if len(rel) == 4: rows.append((sp, fam, F[sp][fam], rel))
            else: print("skip (target unreachable)", sp, fam, sorted(rel))
    def outcome(rs, feat, thr):  # set-mean per key, sets weighted equally
        per = {}
        for sp, fam, f, rel in rs:
            take = f[feat] < thr if feat == "h" else f[feat] > thr
            per.setdefault(sp, []).append([rel[k] if take else 0.0 for k in KEYS])
        return {sp: np.mean(v, 0) for sp, v in per.items()}
    def best(rs):
        cand = []
        for feat in ("h", "m"):
            vals = sorted({f[feat] for _, _, f, _ in rs})
            for thr in [vals[0] - 1e-6] + [(a + b) / 2 for a, b in zip(vals, vals[1:])] + [vals[-1] + 1e-6]:
                o = outcome(rs, feat, thr); cand.append((float(np.mean([v.mean() for v in o.values()])), feat, thr))
        return min(cand)
    res = {}
    for sp in SPLITS:
        train = [r for r in rows if r[0] != sp]; test = [r for r in rows if r[0] == sp]
        score, feat, thr = best(train)
        o = outcome(test, feat, thr).get(sp, np.zeros(4))
        chosen = [r[1] for r in test if (r[2][feat] < thr if feat == "h" else r[2][feat] > thr)]
        res[sp] = {"feature": feat, "threshold": thr, "train_score": score, "heldout": dict(zip(KEYS, map(float, o))), "it2_families": chosen, "families": len(test)}
        print(f"{sp:12s} {feat} thr {thr:.3f} | held-out " + " ".join(f"{v:+.2f}" for v in o) + f" | IT2 on {len(chosen)}/{len(test)}")
    m = np.mean([list(v["heldout"].values()) for v in res.values()], 0)
    worst = np.max([list(v["heldout"].values()) for v in res.values()], 0)
    print("mean over sets:", " ".join(f"{v:+.2f}" for v in m), "| worst set:", " ".join(f"{v:+.2f}" for v in worst))
    json.dump({"per_set": res, "mean": dict(zip(KEYS, map(float, m))), "worst_set": dict(zip(KEYS, map(float, worst)))}, open("research/claude_p17is_select.json", "w"), indent=1)


if __name__ == "__main__":
    main()
