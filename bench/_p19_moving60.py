"""P19 vs P18 temporal on all 60 moving QRISP segments (the P18/P19 runs used every 5th = 12). Runs _p18_temporal.main
on the 48 remaining segments with two series only, P18 T and P19 final T (Stability 0.65), into out_raw.json; then reads
every segment (these 48 + the 12 of claude_p18w_temporal_moving.json / claude_p19final_temporal_moving_ab.json) at
matched g_mid 1.10 / 1.15 / 1.25 and reports P19 / P18 - 1 for amp, camp, lpips, dists (mean and median over segments,
segments where P19 is lower).
usage: python _p19_moving60.py out_raw.json out_summary.json"""
import json, sys
from pathlib import Path
import numpy as np
import _p18_temporal as pt
from _th_eval import segments
from _p18_summary import at, TARGETS, METRICS

ROOT = Path(__file__).resolve().parent
P18, FINAL = ROOT / "baselines" / "AcuityP18.fx", (ROOT.parent / "Acuity.fx").resolve()


def run(raw):
    allseg = list(segments("moving"))
    rest = [s for i, s in enumerate(allseg) if i % 5]
    # main() takes every 5th element of segments(kind): repeat each remaining segment 5 times so it visits each once
    pt.segments = lambda kind: [s for s in rest for _ in range(5)]
    pt.series = lambda p18: {"P18 T": (P18, True, True, 0.65), "P19 T": (FINAL, True, True, 0.65)}
    pt.main(raw, "moving", FINAL)


def summary(raw, out):
    segs = {}
    for k, v in json.load(open(raw)).items(): segs[k] = {n: r for n, r in v["rows"].items()}
    a = json.load(open(ROOT / "research" / "claude_p18w_temporal_moving.json"))
    b = json.load(open(ROOT / "research" / "claude_p19final_temporal_moving_ab.json"))
    for k in a:
        rows = {n.replace("AcuityP18w T", "P18 T"): r for n, r in a[k]["rows"].items() if n.startswith("AcuityP18w T")}
        rows.update({n.replace("AcuityP19final T", "P19 T"): r for n, r in b[k]["rows"].items() if n.startswith("AcuityP19final T")})
        segs[k] = rows
    doc = {"segments": len(segs)}
    for t in TARGETS:
        rel = {m: [] for m in METRICS}
        for k, rows in segs.items():
            p, f = at(rows, "P18 T", t), at(rows, "P19 T", t)
            if p and f:
                for m in METRICS: rel[m].append(f[m] / p[m] - 1)
        doc[f"g_mid {t}"] = {m: {"mean": float(np.mean(v)), "median": float(np.median(v)), "p19_lower": int(sum(x < 0 for x in v)), "n": len(v)} for m, v in rel.items()}
        print(f"g_mid {t}", " ".join(f"{m} {100 * r['mean']:+.2f}% (median {100 * r['median']:+.2f}%, lower {r['p19_lower']}/{r['n']})" for m, r in doc[f"g_mid {t}"].items()), flush=True)
    Path(out).write_text(json.dumps(doc, indent=1))


if __name__ == "__main__":
    run(sys.argv[1]); summary(sys.argv[1], sys.argv[2])
