"""P22 temporal read-out: series B vs series A from _p21_temporal.py runs (P21_NOBASE), per segment interpolated to matched
g_mid; mean per-segment ratios of amplification, colour amplification, LPIPS, DISTS; plus equal-Strength g_mid - 1 ratio.
usage: python _p22_tsum.py A B run.json [run.json ...]"""
import json, sys
import numpy as np
from _p20_summary import at, METRICS

A, B, runs = sys.argv[1], sys.argv[2], sys.argv[3:]
for f in runs:
    data = json.load(open(f))
    print(f"== {f} ({len(data)} segments)")
    for t in (1.10, 1.15, 1.25):
        pairs = [(at(s["rows"], B, t), at(s["rows"], A, t)) for s in data.values()]
        pairs = [(b, a) for b, a in pairs if a and b]
        if pairs:
            print(f"  g_mid {t}: n{len(pairs)} " + " ".join(f"{m} {100 * np.mean([b[m] / a[m] - 1 for b, a in pairs]):+.2f}%" for m in METRICS))
    for S in (0.8, 1.5):
        v = [(s["rows"][f"{B} S{S}"]["g_mid"] - 1) / (s["rows"][f"{A} S{S}"]["g_mid"] - 1) - 1 for s in data.values()
             if f"{B} S{S}" in s["rows"] and f"{A} S{S}" in s["rows"]]
        if v: print(f"  equal Strength S{S}: intensity (g_mid - 1) {100 * np.mean(v):+.2f}%")
