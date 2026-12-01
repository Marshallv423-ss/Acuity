"""H5: regionally adaptive fine-pattern protection (Strength absolute). -> research/claude_h5_{split}.json"""
import sys
import candidate_ref as cr
from candidate_ref import Controls, spatial
from eval_global import run
def tier(fast, gamma):
    def fn(x):
        old = cr.PROT_GAMMA; cr.PROT_GAMMA = gamma
        try: return spatial(x, Controls(), fast)
        finally: cr.PROT_GAMMA = old
    return fn
which = sys.argv[1]
cands = {"input": lambda x: x}
for name, fast in [t for t in (("HQ", False), ("Fast", True), ("Lite", 2)) if t[0] in sys.argv[3].split(",")]:
    for g in [float(v) for v in sys.argv[2].split(",")]:
        cands[f"{name} g{g}"] = tier(fast, g)
run(which, 40, cands, out=f"research/claude_h5_{which}.json")
