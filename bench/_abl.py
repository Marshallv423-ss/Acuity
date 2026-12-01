import torch, sys
from exp_p4 import model, famscore
cands = {"input": lambda x: x, "ship": model({}), "stab0": model({"stab": 0.0}), "nolimit": model({"limit": False}),
         "stab0 nolimit": model({"stab": 0.0, "limit": False}), "conf1": model({"conf": 1.0}), "margin+.1": model({"margin_add": 0.1}),
         "m=1": model({"lo": 1.0, "hi": 1.0})}
for name, fn in cands.items():
    f, _ = famscore(fn, "val", 20)
    print(f"{name:14s}", " | ".join(f"{fam[:5]} lp {v['lpips']:.4f} dt {v['detail_rmse']:.2f} lo {v['low_detail_rmse']:.2f} tx {v['texture_db']:.2f} oor {v['out_of_range']:.2f}" for fam, v in f.items() if fam in ("sharp", "blur", "upscale", "noise")), flush=True)
