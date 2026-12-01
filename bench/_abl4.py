import sys, json
from exp_p4 import model, famscore, probes
from exp_spatial import setup
from select_settings import summary_score
grid = json.loads(sys.argv[1]); split = sys.argv[2] if len(sys.argv) > 2 else "val"; count = int(sys.argv[3]) if len(sys.argv) > 3 else 20
for o in grid:
    fn = model(o)
    f, res = famscore(fn, split, count); pr = probes(fn)
    comp = float(summary_score(res, setup(split, count)[3]))
    print(f"{json.dumps(o)[:60]:60s} comp {comp:.4f}", " | ".join(f"{fam[:5]} {v['lpips']:.4f}/{v['detail_rmse']:.2f}/{v['low_detail_rmse']:.2f}/{v['texture_db']:.2f}" for fam, v in f.items()), "| ng", f"{pr['noise_gain']:.3f}", pr["tex"], flush=True)
