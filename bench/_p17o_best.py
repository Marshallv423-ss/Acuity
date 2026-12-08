"""O3: best-achievable LPIPS per family (min over each method's Strength grid, the user's own tuning) vs P16's,
for every candidate built so far, eight sets (plus GameIR where present). Relative %, set means (families averaged).
-> research/claude_p17o_best.json"""
import json, re, glob
import numpy as np

SPLITS = ("qrisp_test", "arm_nss", "val", "dev", "fh6_dev", "bsds_val", "splat_dev", "srgd_test", "gameir_test")
files = [f for f in glob.glob("research/claude_p17[ytem]_*_*.json") if any(f.endswith(f"_{s}.json") for s in SPLITS + ("qrisp",)) and "evidence" not in f and "artifact" not in f]
res = {}
for p in files:
    sp = "qrisp_test" if p.endswith("_qrisp.json") else max((s for s in SPLITS if p.endswith(f"_{s}.json")), key=len)
    d = json.load(open(p))
    for fam, items in d.items():
        if not isinstance(items, dict) or not all(isinstance(v, dict) for v in items.values()): continue
        best = {}
        for it, rows in items.items():
            for n, r in rows.items():
                if not isinstance(r, dict) or "lpips" not in r: continue
                m = re.match(r"(.+) S[\d.]+$", n); c = m.group(1) if m else n
                best.setdefault(c, []).append(r["lpips"])
        # per item min over S, then mean over items
        per = {}
        for it, rows in items.items():
            for n, r in rows.items():
                if not isinstance(r, dict) or "lpips" not in r: continue
                m = re.match(r"(.+) S[\d.]+$", n); c = m.group(1) if m else n
                per.setdefault(c, {}).setdefault(it, []).append(r["lpips"])
        mins = {c: np.mean([min(v) for v in its.values()]) for c, its in per.items()}
        base = mins.get("P15 HQ")
        if base is None: continue
        for c, v in mins.items():
            if c in ("P15 HQ", "Input") or c.startswith("USM"): continue
            res.setdefault(c, {}).setdefault(sp, []).append(100 * (v / base - 1))
out = {}
for c, v in res.items():
    sm = {sp: float(np.mean(x)) for sp, x in v.items()}
    out[c] = sm
rank = sorted(out.items(), key=lambda t: np.mean(list(t[1].values())))
for c, sm in rank[:15]:
    print(f"{c:18s} mean {np.mean(list(sm.values())):+5.2f} worst {max(sm.values()):+5.2f} | " + " ".join(f"{s[:6]}:{v:+.1f}" for s, v in sm.items()))
json.dump(out, open("research/claude_p17o_best.json", "w"), indent=1)
