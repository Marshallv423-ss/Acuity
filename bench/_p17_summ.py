"""Compact matched-intensity summary: per family, mean relative LPIPS change (%) vs baseline, plus d_detail and g_hf ratio.
Usage: python _p17_summ.py <json> <baseline> <targets> <series...>"""
import json, sys
from _ng_matched import compare
d = json.load(open(sys.argv[1])); base = sys.argv[2]; tg = [float(t) for t in sys.argv[3].split(",")]; ser = sys.argv[4:]
for key in ("g_mid", "g_grad"):
    res = compare(d, key, tg, base, ser, boot=1000)
    for fam, byt in res.items():
        for t, rows in byt.items():
            b = rows.get(base)
            if not b: continue
            out = []
            for s in ser:
                r = rows.get(s)
                if r: out.append(f"{s} {100 * r['d_lpips'] / (r['lpips'] - r['d_lpips']):+.1f}% [{1e3*r['ci_lpips'][0]:+.1f},{1e3*r['ci_lpips'][1]:+.1f}] det{r['d_detail_rmse']:+.2f} hf{r['g_hf']/b['g_hf']:.2f} n{r['n']}")
            print(f"{key:6s} {t:5s} {fam[:22]:22s} | " + " | ".join(out))
