"""H2: noise-floor estimator (min over 8x8 blocks vs pooled 16x16 / 32x32) x gain kappa, HQ. -> research/claude_h2_{split}.json"""
import sys
import candidate_ref as cr
from candidate_ref import Controls, spatial
from eval_global import run
def tier(fast, pool, kappa):
    def fn(x):
        old = cr.QUIET_POOL, cr.NOISE_GAIN; cr.QUIET_POOL, cr.NOISE_GAIN = pool, kappa
        try: return spatial(x, Controls(), fast)
        finally: cr.QUIET_POOL, cr.NOISE_GAIN = old
    return fn
which = sys.argv[1]
cands = {"input": lambda x: x}
for spec in sys.argv[2].split(";"):
    pool, kappa = spec.split(":")
    cands[f"HQ p{pool} k{kappa}"] = tier(False, int(pool), float(kappa))
run(which, 40, cands, out=f"research/claude_h2_{which}.json")
