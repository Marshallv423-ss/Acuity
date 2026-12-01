"""H9 control: uniformly scaled peak allowance on train (same frontier test as the softness gate). -> research/claude_h9b_train.json"""
import candidate_ref as cr
from candidate_ref import Controls, spatial
from eval_global import run
base = cr.FITS[False]
def peaks(scale):
    fit = base[:8] + (base[8] * scale,) + base[9:]
    def fn(x):
        cr.FITS[False] = fit
        try: return spatial(x, Controls(), False)
        finally: cr.FITS[False] = base
    return fn
run("train", 40, {"HQ peaks x0.75": peaks(0.75), "HQ peaks x0.5": peaks(0.5), "HQ peaks x0.25": peaks(0.25)}, out="research/claude_h9b_train.json")
