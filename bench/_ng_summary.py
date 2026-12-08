"""Compact matched table: per family x target, every series: n, LPIPS (delta vs base [95% CI]), detail delta, g_hf, oor.
Usage: python _ng_summary.py <key> <targets> <base> <json...> -- <prefixes...>"""
import json, sys
from _ng_matched import compare
a = sys.argv[1:]; key, targets, base = a[0], [float(t) for t in a[1].split(",")], a[2]
i = a.index("--"); files, pre = a[3:i], a[i + 1:]
for f in files:
    res = compare(json.load(open(f)), key, targets, base, pre)
    for fam, byt in res.items():
        for t, rows in byt.items():
            b = rows.get(base)
            if not b: continue
            line = f"{fam[:14]:14s} {key}{t} n{b['n']:2d} base lp {b['lpips']:.4f} det {b['detail_rmse']:.2f} ghf {b['g_hf']:.2f} oor {b['oor']:.2f} |"
            for s, r in sorted(rows.items()):
                if s == base: continue
                sig = "*" if r["ci_lpips"][1] < 0 else ("!" if r["ci_lpips"][0] > 0 else " ")
                line += f" {s.split(' ', 1)[-1][:12]}: {r['d_lpips']*1e3:+.1f}{sig} det{r['d_detail_rmse']:+.2f} ghf{r['g_hf']:.2f} n{r['n']} |"
            print(line)
