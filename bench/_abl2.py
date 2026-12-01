import torch, sys
from exp_p4 import model, famscore, probes
cands = {"ship": {}, "fsel 1.0/.5": {"fsel": (1.0, 0.5)}, "fsel 1.4/.6": {"fsel": (1.4, 0.6)}, "fsel 2.0/.8": {"fsel": (2.0, 0.8)},
         "fsel 1.4/.6 ptex1": {"fsel": (1.4, 0.6), "peak_tex": 1.0}}
for name, o in cands.items():
    fn = model(o)
    f, _ = famscore(fn, "val", 20); pr = probes(fn)
    print(f"{name:18s}", " | ".join(f"{fam[:5]} lp {v['lpips']:.4f} dt {v['detail_rmse']:.2f} lo {v['low_detail_rmse']:.2f} tx {v['texture_db']:.2f} oor {v['out_of_range']:.2f}" for fam, v in f.items()), "| ng", f"{pr['noise_gain']:.3f}", pr["tex"], flush=True)
