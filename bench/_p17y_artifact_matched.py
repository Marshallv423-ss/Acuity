"""Matched-artifact read-out (the goal's "stronger useful sharpening at equivalent artifact levels"): per clip, the
artifact budget is P16's value of an artifact metric (oor = out-of-range overshoot, g_hf = high-band gain, i.e.
noise/aliasing amplification) at its own g_mid target (1.15 / 1.25). Each candidate's g_mid and LPIPS are interpolated
at the same artifact value on its own Strength curve. Reported per set: mean relative g_mid gain (%) and mean relative
LPIPS (%) vs P16 at equal artifact, over families (clips averaged inside a family). Uses existing _ng_eval outputs.
usage: python _p17y_artifact_matched.py out.json "<cand1>,<cand2>" file1.json [file2.json ...]"""
import json, re, sys
import numpy as np

TARGETS = (1.15, 1.25)
ART = ("oor", "g_hf")


def curves(rows):
    out = {}
    for name, r in rows.items():
        m = re.match(r"(.+) S([\d.]+)$", name)
        if m: out.setdefault(m.group(1), []).append(r)
    return out


def at(rr, key, t, fields):
    rr = sorted(rr, key=lambda r: r[key]); g = np.array([r[key] for r in rr])
    if np.any(np.diff(g) <= 0) or not (g[0] <= t <= g[-1]): return None
    return {f: float(np.interp(t, g, [r[f] for r in rr])) for f in fields}


def table(path, cands):
    d = json.load(open(path)); first = next(iter(next(iter(d.values())).values()))
    base = "P15 HQ" if any(k.startswith("P15 HQ") for k in first) else "P16 HQ"
    out = {}
    for fam, items in d.items():
        acc = {}
        for item, rows in items.items():
            cv = curves(rows)
            if base not in cv: continue
            for t in TARGETS:
                b = at(cv[base], "g_mid", t, ("oor", "g_hf", "lpips"))
                if b is None: continue
                for a in ART:
                    for c in cands:
                        if c not in cv: continue
                        v = at(cv[c], a, b[a], ("g_mid", "lpips"))
                        if v is None: continue
                        acc.setdefault((c, a, t), []).append((100 * (v["g_mid"] / t - 1), 100 * (v["lpips"] / b["lpips"] - 1)))
        for (c, a, t), v in acc.items():
            out.setdefault(c, {}).setdefault(f"{a}@{t}", {})[fam] = {"g_mid_gain_pct": float(np.mean([x[0] for x in v])),
                                                                       "rel_lpips_pct": float(np.mean([x[1] for x in v])), "clips": len(v)}
    return out


if __name__ == "__main__":
    out_path, cands, files = sys.argv[1], sys.argv[2].split(","), sys.argv[3:]
    res = {}
    for p in files:
        name = p.replace("\\", "/").split("/")[-1].replace(".json", "").split("_", 3)[-1]
        tb = table(p, cands); res[name] = tb
        for c in cands:
            v = tb.get(c, {})
            cells = []
            for a in ART:
                for t in TARGETS:
                    k = f"{a}@{t}"
                    if k in v:
                        gm = np.mean([x["g_mid_gain_pct"] for x in v[k].values()]); lp = np.mean([x["rel_lpips_pct"] for x in v[k].values()])
                        cells.append(f"{k} g{gm:+5.1f}% L{lp:+5.1f}%")
                    else: cells.append(f"{k} n/a")
            print(f"{name:10s} {c:14s} " + " | ".join(cells))
    json.dump(res, open(out_path, "w"), indent=1)
