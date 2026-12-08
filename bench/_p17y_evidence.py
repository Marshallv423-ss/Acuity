"""Evidence table: relative LPIPS vs P16 at matched intensity (g_mid / g_grad 1.15, 1.25), mean over families per data
set, for several candidates measured in the same result files. Also counts families worse than +1.5%.
usage: python _p17y_evidence.py out.json "<cand1>,<cand2>,..." file1.json [file2.json ...]
(baseline: "P15 HQ" if present in the file, else "P16 HQ")"""
import json, sys
import numpy as np
from _ng_matched import compare

KEYS = (("g_mid", 1.15), ("g_mid", 1.25), ("g_grad", 1.15), ("g_grad", 1.25))


def table(path, cands):
    d = json.load(open(path))
    first = next(iter(next(iter(d.values())).values()))
    base = "P15 HQ" if any(k.startswith("P15 HQ") for k in first) else "P16 HQ"
    out = {}
    for key, t in KEYS:
        for f, byt in compare(d, key, [t], base, cands).items():
            rows = byt.get(f"{t}", {})
            if base not in rows: continue
            for c in cands:
                if c in rows:
                    out.setdefault(c, {}).setdefault(f"{key}{t}", {})[f] = {
                        "rel": 100 * rows[c]["d_lpips"] / rows[base]["lpips"], "d_detail": rows[c]["d_detail_rmse"]}
    return out


if __name__ == "__main__":
    out_path, cands, files = sys.argv[1], sys.argv[2].split(","), sys.argv[3:]
    res = {}
    for p in files:
        name = p.replace("\\", "/").split("/")[-1].replace(".json", "").split("_", 3)[-1]
        tb = table(p, cands); res[name] = tb
        line = f"{name:10s}"
        for c in cands:
            v = tb.get(c, {})
            means = [np.mean([x["rel"] for x in v[k].values()]) if k in v else float("nan") for k in (f"{a}{b}" for a, b in KEYS)]
            worse = sum(x["rel"] > 1.5 for k in v for x in v[k].values()); n = sum(len(v[k]) for k in v)
            line += f" | {c}: " + " ".join(f"{m:+5.1f}" for m in means) + f" (>1.5%: {worse}/{n})"
        print(line)
    json.dump(res, open(out_path, "w"), indent=1)
