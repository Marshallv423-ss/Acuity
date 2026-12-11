"""P21 temporal read-out: per segment each series interpolated over its Strength grid to matched g_mid; amplification,
colour amplification, LPIPS, DISTS as mean per-segment ratios vs P20 (spatial) and P20 T; plus the equal-Strength
intensity bias (g_mid - 1 vs P20 spatial at S 0.8 / 1.5). usage: python _p21_summary.py out.json run.json [run2.json ...]"""
import json, sys
from pathlib import Path
import numpy as np
from _p20_summary import at, METRICS
TARGETS = (1.10, 1.15, 1.25)


def main(out, *runs):
    data = {}
    for f in runs:
        for k, seg in json.load(open(f)).items():
            data.setdefault(k, {"rows": {}})["rows"].update(seg["rows"])
    names = sorted({n.rsplit(" S", 1)[0] for seg in data.values() for n in seg["rows"]})
    doc = {}
    for t in TARGETS:
        print(f"== g_mid {t} ({len(data)} segments)")
        for n in names:
            r = {}
            for ref in ("P20", "P20 T"):
                pairs = [(at(s["rows"], n, t), at(s["rows"], ref, t)) for s in data.values()]
                pairs = [(a, b) for a, b in pairs if a and b]
                for m in METRICS:
                    if pairs: r[f"{m}_{ref}"] = 100 * float(np.mean([a[m] / b[m] - 1 for a, b in pairs]))
                r["n"] = len(pairs)
            doc[f"{n} g{t}"] = r
            if "amp_P20 T" in r:
                print(f"  {n:14s} n{r['n']:2d} vs P20 T: amp {r['amp_P20 T']:+.2f}% camp {r['camp_P20 T']:+.2f}% LPIPS {r['lpips_P20 T']:+.2f}% DISTS {r['dists_P20 T']:+.2f}%"
                      f" | vs P20: amp {r['amp_P20']:+.2f}% LPIPS {r['lpips_P20']:+.2f}%")
    for S in (0.8, 1.5):
        line = []
        for n in names:
            v = [((s["rows"][f"{n} S{S}"]["g_mid"] - 1) / (s["rows"][f"P20 S{S}"]["g_mid"] - 1) - 1) * 100
                 for s in data.values() if f"{n} S{S}" in s["rows"] and f"P20 S{S}" in s["rows"]]
            if v: line.append(f"{n} {np.mean(v):+.2f}%"); doc[f"{n} bias S{S}"] = float(np.mean(v))
        print(f"equal-Strength intensity bias S{S} (g-1 vs P20 spatial): " + "  ".join(line))
    Path(out).write_text(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
