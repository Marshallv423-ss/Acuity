"""Matched-intensity comparison for _ng_eval.py output, with paired clip-level bootstrap intervals.
For every clip, each series (rows named '<series> S..' / ' a..') is interpolated at the target intensity on that
clip's own intensity curve; differences vs the baseline series are then averaged over the clips of a family and a
95% bootstrap interval is drawn by resampling clips (the independent unit). Clips outside a series' range are skipped.
Usage: python _ng_matched.py <json> <key: g_mid|g_grad|g_hf> <targets comma> <baseline series> <series prefixes...>"""
import json, re, sys
import numpy as np

METRICS = ("lpips", "detail_rmse", "g_hf", "g_mid", "g_grad", "oor", "texture_db", "psnr", "dists")  # dists only when present (NG_DISTS=1)


def series_of(rows, prefixes):
    out = {}
    for name, r in rows.items():
        base = re.sub(r" [Ssa][\d.]+$", "", name)
        if base in prefixes or any(base.startswith(p) for p in prefixes): out.setdefault(base, []).append(r)
    return out


def interp(rr, key, t):
    rr = sorted(rr, key=lambda r: r[key]); g = np.array([r[key] for r in rr])
    if not (g[0] - 1e-3 <= t <= g[-1] + 1e-3): return None
    return {k: float(np.interp(t, g, [r[k] for r in rr])) for k in METRICS if k in rr[0]}


def compare(d, key, targets, base, prefixes, boot=2000, seed=0):
    rng = np.random.default_rng(seed)
    res = {}
    for fam, items in d.items():
        for t in targets:
            vals = {}
            for item, rows in items.items():
                ser = series_of(rows, [base] + prefixes)
                b = interp(ser.get(base, []), key, t) if base in ser else None
                if b is None: continue
                for sname, rr in ser.items():
                    v = interp(rr, key, t)
                    if v is not None: vals.setdefault(sname, []).append((v, b))
            for sname, pairs in vals.items():
                n = len(pairs)
                r = {"n": n}
                for k in METRICS:
                    if k not in pairs[0][0] or k not in pairs[0][1]: continue
                    diff = np.array([v[k] - b[k] for v, b in pairs]); mean_v = float(np.mean([v[k] for v, _ in pairs]))
                    bs = diff[rng.integers(0, n, (boot, n))].mean(1) if n > 1 else np.array([diff.mean()])
                    r[k] = mean_v; r["d_" + k] = float(diff.mean()); r["ci_" + k] = (float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5)))
                res.setdefault(fam, {}).setdefault(f"{t}", {})[sname] = r
    return res


def show(res, base):
    for fam, byt in res.items():
        print("==", fam)
        for t, rows in byt.items():
            nb = rows.get(base, {}).get("n", 0)
            print(f"  target {t} (clips with baseline: {nb})")
            for s, r in sorted(rows.items(), key=lambda kv: kv[1]["lpips"]):
                print(f"    {s:24s} n{r['n']:2d} lp {r['lpips']:.4f} d {r['d_lpips']:+.4f} [{r['ci_lpips'][0]:+.4f},{r['ci_lpips'][1]:+.4f}]"
                      f" det {r['detail_rmse']:.2f} d {r['d_detail_rmse']:+.2f} ghf {r['g_hf']:.3f} oor {r['oor']:.2f} tex {r['texture_db']:+.2f}")


if __name__ == "__main__":
    d = json.load(open(sys.argv[1])); key = sys.argv[2]; targets = [float(t) for t in sys.argv[3].split(",")]
    base, pre = sys.argv[4], sys.argv[5:]
    show(compare(d, key, targets, base, pre), base)
