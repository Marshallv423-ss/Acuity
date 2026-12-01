"""H9: gate HQ/Fast soft-peak allowance by peak softness rho = |x2+y2| / (|x1|+|y1|) (resolved peak ~0.25, smooth ~1).
Fit on train. -> research/claude_h9_<split>.json"""
import sys
import candidate_ref as cr
from candidate_ref import Controls, spatial
from eval_global import run
split = sys.argv[1] if len(sys.argv) > 1 else "train"
grid = [tuple(map(float, g.split(","))) for g in sys.argv[2:]] or [(0.3, 0.2), (0.35, 0.3), (0.4, 0.3), (0.3, 0.4)]
def variant(ps, fast=False):
    def fn(x):
        cr.PEAK_SOFT = ps
        try: return spatial(x, Controls(), fast)
        finally: cr.PEAK_SOFT = None
    return fn
cands = {"input": lambda x: x, "HQ": variant(None)}
for g in grid: cands[f"HQ soft{g[0]},{g[1]}"] = variant(g)
fast_g = grid[0]
cands["Fast"] = variant(None, True); cands[f"Fast soft{fast_g[0]},{fast_g[1]}"] = variant(fast_g, True)
d = run(split, 40 if split != "indep" else 0, cands, out=f"research/claude_h9_{split}.json")
