"""Matched-temporal read-out (pre-registered in research/P17_RESEARCH.md, cycle TQ): at equal temporal-error amplification
A, which series reaches more mid-band gain, and how do LPIPS / DISTS compare with P16 at that same shimmer?
Per scene: g_mid*(A) = mean over segments of the g_mid at which the series' amplification equals A (interpolated over its
strength grid; segments that do not bracket A are skipped). Then per tile of the perceptual run, LPIPS / DISTS are
interpolated at the scene's g_mid*(A); relative % vs P16 = mean over tiles; mean over base-scene groups.
usage: python _v2_matched_temporal.py out.json temporal.json "<series1>,<series2>" eval_train.json eval_train2.json"""
import json, re, sys
import numpy as np
from qrisp_train_data import GROUPS

BASE, LEVELS = "P15 HQ", (1.2, 1.3)
ser_of = lambda n: re.sub(r" [Ssa][\d.]+$", "", n)


def gmid_at(temporal, series, A):
    out = {}
    for scene, segs in temporal["segments"].items():
        v = []
        for r in segs.values():
            rr = sorted([x for n, x in r["rows"].items() if ser_of(n) == series], key=lambda x: x["amp"])
            a = [x["amp"] for x in rr]
            if a and a[0] <= A <= a[-1]: v.append(float(np.interp(A, a, [x["g_mid"] for x in rr])))
        if v: out[scene] = float(np.mean(v))
    return out


def metric_at(evald, scene, series, g, m):
    vals = []
    for item, rows in evald.get(scene, {}).items():
        rr = sorted([x for n, x in rows.items() if ser_of(n) == series], key=lambda x: x["g_mid"])
        gs = [x["g_mid"] for x in rr]
        if gs and gs[0] <= g <= gs[-1]: vals.append(float(np.interp(g, gs, [x[m] for x in rr])))
        else: vals.append(np.nan)
    return np.array(vals)


def main(out, tpath, series, epaths):
    T = json.load(open(tpath)); E = {}
    for p in epaths: E.update(json.load(open(p)))
    res = {}
    for A in LEVELS:
        gb = gmid_at(T, BASE, A)
        for s in series:
            gs = gmid_at(T, s, A); per = {}
            for scene in gb:
                if scene not in gs or scene not in E: continue
                e = {"g_mid_base": gb[scene], "g_mid": gs[scene]}
                for m in ("lpips", "dists"):
                    b = metric_at(E, scene, BASE, gb[scene], m); c = metric_at(E, scene, s, gs[scene], m)
                    ok = ~np.isnan(b) & ~np.isnan(c)
                    e[m] = float(100 * (c[ok].mean() / b[ok].mean() - 1)) if ok.any() else None; e[f"n_{m}"] = int(ok.sum())
                per[scene] = e
            grp = {}
            for sc, e in per.items(): grp.setdefault(GROUPS.get(sc, sc), []).append(e)
            summ = {k: float(np.mean([np.mean([x[k] for x in v if x[k] is not None]) for v in grp.values()])) for k in ("g_mid_base", "g_mid", "lpips", "dists")}
            res[f"{s} @A{A}"] = {"summary": summ, "per_scene": per}
            print(f"{s:8s} A={A}: g_mid {summ['g_mid']:.3f} vs P16 {summ['g_mid_base']:.3f} | LPIPS {summ['lpips']:+.2f}% DISTS {summ['dists']:+.2f}% "
                  f"({len(per)} scenes)")
    json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3].split(","), sys.argv[4:])
