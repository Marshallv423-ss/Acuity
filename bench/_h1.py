"""H1: curvature term in the grain-support structure energy. Sweep on a split (train to select, val to confirm).
-> research/claude_h1_{split}.json"""
import sys
import candidate_ref as cr
from candidate_ref import Controls, spatial
from eval_global import run
def tier(fast, beta, controls=Controls()):
    def fn(x):
        old = cr.SUPPORT_CURV; cr.SUPPORT_CURV = beta
        try: return spatial(x, controls, fast)
        finally: cr.SUPPORT_CURV = old
    return fn
which = sys.argv[1]
betas = [float(b) for b in sys.argv[2].split(",")]
tiers = [t for t in (("HQ", False), ("Fast", True), ("Lite", 2)) if t[0] in sys.argv[3].split(",")]
cands = {"input": lambda x: x}
for name, fast in tiers:
    for b in betas:
        cands[f"{name} b{b}"] = tier(fast, b)
run(which, 40, cands, out=f"research/claude_h1_{which}.json")
