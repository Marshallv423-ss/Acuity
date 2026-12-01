import sys
import candidate_ref as cr
from candidate_ref import Controls, spatial
from eval_global import run
def tier(fast, adaptive, relative):
    def fn(x):
        o = (cr.ADAPTIVE, cr.RELATIVE); cr.ADAPTIVE, cr.RELATIVE = adaptive, relative
        try: return spatial(x, Controls(), fast)
        finally: cr.ADAPTIVE, cr.RELATIVE = o
    return fn
which = sys.argv[1]
cands = {"input": lambda x: x, "HQ fixed": tier(False, False, False), "HQ P5": tier(False, True, False), "HQ P6 rel": tier(False, True, True),
         "Lite fixed": tier(2, False, False), "Lite P6 rel": tier(2, True, True)}
run(which, int(sys.argv[2]), cands, out=f"research/claude_p6_{which}.json")
