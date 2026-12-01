import torch, json
from exp_p4 import model, famscore
V = None
out = {}
for mv in (0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.5):
    f, res = famscore(model({"lo": mv, "hi": mv}), "val", 20)
    out[mv] = {v: {k: sum(d[k]) / len(d[k]) for k in ("lpips", "detail_rmse", "low_detail_rmse", "gradient_rmse")} for v, d in res.items()}
    print(mv, flush=True)
json.dump(out, open("research/claude_p4_msweep_val.json", "w"), indent=1)
vs = list(out[1.0])
print("variant".ljust(20), "best m (lpips) | best m (detail) | best m (gradient)")
for v in vs:
    b = lambda k: min(out, key=lambda mv: out[mv][v][k])
    print(v.ljust(20), b("lpips"), b("detail_rmse"), b("gradient_rmse"), " lp:", " ".join(f"{out[mv][v]['lpips']:.4f}" for mv in out))
