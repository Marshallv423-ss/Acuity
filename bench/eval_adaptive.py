"""Phase 3 (Claude): exact-mirror comparison of ACUITY_ADAPTIVE=1 vs 0 for all tiers.
Usage: python eval_adaptive.py [val|indep] [count] [tag]  -> research/claude_<tag>_<set>.json (tag default "adaptive")"""
import sys
import candidate_ref as cr
from candidate_ref import Controls, spatial
from eval_global import run


def tier(fast, adaptive, controls=Controls()):
    def fn(x):
        old = cr.ADAPTIVE
        cr.ADAPTIVE = adaptive
        try:
            return spatial(x, controls, fast)
        finally:
            cr.ADAPTIVE = old
    return fn


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "val"
    cands = {"input": lambda x: x}
    for name, fast in (("HQ", False), ("Fast", True), ("Lite", 2)):
        cands[name] = tier(fast, False)
        cands[name + " adapt"] = tier(fast, True)
    run(which, int(sys.argv[2]) if len(sys.argv) > 2 else 40, cands, out=f"research/claude_{sys.argv[3] if len(sys.argv) > 3 else 'adaptive'}_{which}.json")
