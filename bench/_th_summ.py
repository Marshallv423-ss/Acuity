"""Cycle TH read-out: per segment, each series interpolated at matched g_mid (1.15, 1.25) over its strength grid;
relative to P16 at the same g_mid. usage: python _th_summ.py file.json [file2.json]"""
import json, sys
import numpy as np
from qrisp_train_data import GROUPS
SER = ("P16", "T0", "T1", "TH a", "TH b")


def at(rows, s, t, k):
    rr = sorted([v for n, v in rows.items() if n.rsplit(" S", 1)[0] == s], key=lambda v: v["g_mid"])
    g = [v["g_mid"] for v in rr]
    return float(np.interp(t, g, [v[k] for v in rr])) if g[0] <= t <= g[-1] else None


def main(files):
    D = {}
    for f in files: D.update(json.load(open(f)))
    for t in (1.15, 1.25):
        print(f"--- g_mid {t}  ({len(D)} segments)")
        for s in SER:
            per = {}
            for key, r in D.items():
                vals = {k: at(r["rows"], s, t, k) for k in ("amp", "lpips", "dists", "dev_p16")}
                b = {k: at(r["rows"], "P16", t, k) for k in ("amp", "lpips", "dists")}
                if None in vals.values() or None in b.values(): continue
                per.setdefault(GROUPS.get(key.split("/")[0], key.split("/")[0]), []).append(
                    (vals["amp"], 100 * (vals["lpips"] / b["lpips"] - 1), 100 * (vals["dists"] / b["dists"] - 1), vals["dev_p16"], key))
            g = {k: np.mean([x[:4] for x in v], 0) for k, v in per.items()}
            mean = np.mean(list(g.values()), 0); worst = max(g.items(), key=lambda kv: kv[1][1])
            n = sum(len(v) for v in per.values())
            print(f"{s:5s} amp {mean[0]:.3f} | LPIPS {mean[1]:+.2f}% DISTS {mean[2]:+.2f}% | worst group LPIPS {worst[1][1]:+.2f} ({worst[0]}) | |d| {mean[3]:.2f} codes | n {n}")
    # equal-flicker read-out: g_mid at which each series reaches P16's amplification at g_mid 1.15
    print("--- g_mid at P16's flicker at g_mid 1.15")
    for s in SER:
        gs = []
        for key, r in D.items():
            A = at(r["rows"], "P16", 1.15, "amp")
            rr = sorted([v for n, v in r["rows"].items() if n.rsplit(" S", 1)[0] == s], key=lambda v: v["amp"])
            a = [v["amp"] for v in rr]
            if A is not None and a[0] <= A <= a[-1]: gs.append(float(np.interp(A, a, [v["g_mid"] for v in rr])))
        print(f"{s:5s} g_mid {np.mean(gs):.3f} (n {len(gs)})")


if __name__ == "__main__":
    main(sys.argv[1:])
