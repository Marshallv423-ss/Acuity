"""Grid over exp mapping on a split; prints composite + family LPIPS/detail."""
import sys, json, itertools
from exp_p4 import model, famscore
from exp_spatial import setup
from select_settings import summary_score
split = sys.argv[1]; count = int(sys.argv[2])
grid = json.loads(sys.argv[3])
rows = []
for o in grid:
    fn = model(o)
    f, res = famscore(fn, split, count)
    comp = float(summary_score(res, setup(split, count)[3]))
    rows.append((o, comp, f))
    print(f"{json.dumps(o):70s} comp {comp:.4f} | " + " ".join(f"{k[:5]} {v['lpips']:.4f}/{v['detail_rmse']:.2f}" for k, v in f.items()), flush=True)
