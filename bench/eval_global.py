"""Phase 3 (Claude): full-metric family means for frame-adaptive candidates vs HQ on BSDS val and the frozen
independent set (indep_data.py). Usage: python eval_global.py [val|indep] [count]"""
import json, math, sys
import torch
from benchmark_spatial import evaluate
from candidate_ref import Controls, spatial
from restoration_metrics import ImageMetrics
from global_strength import frame_r1

KEYS = ("lpips", "psnr", "detail_rmse", "low_detail_rmse", "texture_db", "gradient_rmse", "chroma_rmse",
        "out_of_range", "frequency_mid", "frequency_high")


def global_hq(k, r0, lo, hi, form="lin", fast=False, base=0.8):
    def fn(x):
        r1 = frame_r1(x); out = []
        for i in range(x.shape[0]):
            d = r1[i].item() - r0
            m = math.exp(k * d) if form == "exp" else 1 + k * d
            out.append(spatial(x[i:i + 1], Controls(strength=base * min(max(m, lo), hi)), fast))
        return torch.cat(out)
    return fn


CANDIDATES = {
    "input": lambda x: x,
    "HQ": lambda x: spatial(x, Controls(), False),
    "A lin4 .45": global_hq(4, .45, .5, 2.5),
    "B exp6 .42": global_hq(6, .42, .6, 3.0, "exp"),
}


def run(which="val", count=40, cands=CANDIDATES, out=None):
    if which == "indep":
        import indep_data
        ids, truth, inputs = indep_data.datasets()
    else:
        from benchmark_spatial import datasets
        ids, truth, inputs = datasets(which, count)
    truth = truth.cuda()
    m = ImageMetrics("cuda", dists=False)
    res = {}
    for name, fn in cands.items():
        with torch.no_grad():
            rows = evaluate(fn, truth, inputs, m)
        fam = {}
        for key, d in rows.items():
            f = key.split("/")[0]
            for k in KEYS:
                fam.setdefault(f, {}).setdefault(k, []).extend(d[k])
        res[name] = {"variants": {k: {kk: sum(v[kk]) / len(v[kk]) for kk in KEYS} for k, v in rows.items()},
                     "families": {f: {k: sum(v) / len(v) for k, v in d.items()} for f, d in fam.items()}}
    print(f"== {which}")
    print(f"{'family':8s} {'method':14s} " + " ".join(f"{k[:9]:>9s}" for k in KEYS))
    for f in next(iter(res.values()))["families"]:
        for name in res:
            v = res[name]["families"][f]
            print(f"{f:8s} {name:14s} " + " ".join(f"{v[k]:9.4f}" for k in KEYS))
    if out:
        json.dump(res, open(out, "w"), indent=1)
    return res


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "val"
    run(which, int(sys.argv[2]) if len(sys.argv) > 2 else 40, out=f"research/claude_global_{which}.json")
