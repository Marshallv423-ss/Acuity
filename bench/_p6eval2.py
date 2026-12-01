import sys
import candidate_ref as cr
from candidate_ref import Controls, spatial
from eval_global import run
def tier(fast, power):
    def fn(x):
        o = (cr.ADAPTIVE, cr.RELATIVE, cr.REL_POWER); cr.ADAPTIVE, cr.RELATIVE, cr.REL_POWER = True, True, power
        try: return spatial(x, Controls(), fast)
        finally: cr.ADAPTIVE, cr.RELATIVE, cr.REL_POWER = o
    return fn
which = sys.argv[1]
cands = {"input": lambda x: x, "HQ nf only": tier(False, 0.0), "HQ rel^0.5": tier(False, 0.5)}
run(which, int(sys.argv[2]), cands, out=f"research/claude_p6b_{which}.json")
