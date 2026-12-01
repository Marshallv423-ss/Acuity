"""H11: gate the HQ/Fast peak allowance by regional softness (mode-2 multiplier m in [0.5, 2]); Strength unchanged.
Fit on train, select on val, check indep. -> research/claude_h11_<split>.json"""
import sys
import candidate_ref as cr
from candidate_ref import Controls, spatial
from eval_global import run
split = sys.argv[1] if len(sys.argv) > 1 else "train"
grid = [tuple(map(float, g.split(","))) for g in sys.argv[2:]] or [(0.5, 0.5), (0.75, 0.5), (1.0, 0.5), (0.5, 1.0)]
def variant(g, fast=False):
    def fn(x):
        cr.PEAK_REGIONAL = g
        try: return spatial(x, Controls(), fast)
        finally: cr.PEAK_REGIONAL = None
    return fn
cands = {"HQ": variant(None)}
for g in grid: cands[f"HQ reg{g[0]},{g[1]}"] = variant(g)
cands["Fast"] = variant(None, True); cands[f"Fast reg{grid[0][0]},{grid[0][1]}"] = variant(grid[0], True)
run(split, 40 if split != "indep" else 0, cands, out=f"research/claude_h11_{split}.json")
