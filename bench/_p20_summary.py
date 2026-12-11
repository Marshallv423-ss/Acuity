"""P20 temporal read-out (research/P20_RESEARCH.md) from _p20_temporal.py outputs: per segment every series is
interpolated over its Strength grid to matched g_mid (1.10 / 1.15 / 1.25); luma and colour amplification and LPIPS/DISTS
pooled as the mean over segments of per-segment values relative to the reference series. Segments where a series
does not reach the target are left out of that comparison and counted.
usage: python _p18_summary.py out.json main_still.json main_moving.json [variant_still.json variant_moving.json]"""
import json, sys
from pathlib import Path
import numpy as np

TARGETS = (1.10, 1.15, 1.25)
REFS = ("P19", "P19 T")
METRICS = ("amp", "camp", "lpips", "dists")


def at(rows, name, t):
    rr = sorted([r for k, r in rows.items() if k.rsplit(" S", 1)[0] == name], key=lambda r: r["g_mid"])
    g = np.array([r["g_mid"] for r in rr])
    if len(rr) < 2 or not (g[0] - 1e-3 <= t <= g[-1] + 1e-3): return None
    return {m: float(np.interp(t, g, [r[m] for r in rr])) for m in METRICS}


def load(main, variant):
    m = json.load(open(main)); v = json.load(open(variant)) if variant and Path(variant).exists() else {}
    for k, seg in v.items():  # add variant series (P19 / P19 T duplicate the main run: deterministic, keep main)
        if k in m:
            m[k]["rows"].update({n: r for n, r in seg["rows"].items() if not n.startswith(("P19 ", "P19 T "))})
    return m


def main(out, still, moving, vstill=None, vmoving=None):
    doc = {}
    for kind, data in (("still", load(still, vstill)), ("moving", load(moving, vmoving))):
        names = sorted({n.rsplit(" S", 1)[0] for seg in data.values() for n in seg["rows"]})
        for t in TARGETS:
            vals = {n: [] for n in names}
            for key, seg in data.items():
                for n in names:
                    vals[n].append(at(seg["rows"], n, t))
            res = {}
            for n in names:
                r = {"reached": sum(v is not None for v in vals[n]), "segments": len(data)}
                for ref in REFS:
                    pairs = [(a, b) for a, b in zip(vals[n], vals[ref]) if a and b]
                    for m in METRICS:
                        if pairs: r[f"{m}_rel_{ref}"] = float(np.mean([a[m] / b[m] - 1 for a, b in pairs]))
                for m in METRICS:
                    ok = [v[m] for v in vals[n] if v]
                    if ok: r[m] = float(np.mean(ok))
                res[n] = r
            doc[f"{kind} g_mid {t}"] = res
            print(f"== {kind} g_mid {t} ({len(data)} segments)")
            for n, r in res.items():
                if "amp_rel_P19" not in r: print(f"  {n:16s} reached {r['reached']}"); continue
                print(f"  {n:16s} n{r['reached']:2d} amp {r['amp']:.3f} ({100 * r['amp_rel_P19']:+.1f}% vs P19, {100 * r['amp_rel_P19 T']:+.1f}% vs P19 T)"
                      f" camp {r['camp']:.3f} ({100 * r['camp_rel_P19']:+.1f}%)  LPIPS {100 * r['lpips_rel_P19']:+.2f}% / {100 * r['lpips_rel_P19 T']:+.2f}%"
                      f"  DISTS {100 * r['dists_rel_P19']:+.2f}% / {100 * r['dists_rel_P19 T']:+.2f}%  (vs P19 / P19 T)")
    Path(out).write_text(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
