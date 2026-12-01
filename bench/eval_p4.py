"""Phase 4 (Claude): full-metric family/variant means of P4 candidates vs shipped (c00150c5) and fixed strength.
Usage: python eval_p4.py [val|indep] [count]  -> research/claude_p4eval_<set>.json"""
import sys
from eval_adaptive import tier
from eval_global import run
from exp_p4 import model
P5 = {"rsmooth": 1, "rmed": True, "valid": 1e-4, "noise": [1, "min"]}
P4 = {"tvk": 3, "rsmooth": 1, "rmed": True, "slope": 4, "pivot": 0.54, "lo": 0.3, "hi": 3, "noise": [1, "min"], "valid": 1e-4}
if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "val"
    cands = {"input": lambda x: x, "HQ fixed": tier(False, False), "HQ shipped": tier(False, True),
             "P5": model(P5), "P5 no-coring": model({**P5, "noise": None}), "P4": model(P4)}
    run(which, int(sys.argv[2]) if len(sys.argv) > 2 else 40, cands, out=f"research/claude_p4eval_{which}.json")
