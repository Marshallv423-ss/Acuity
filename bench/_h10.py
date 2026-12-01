"""H10: is the original's lower overshoot / upscale LPIPS reachable by any HQ operating point? Frontier on indep (analysis only).
Grid: strength x peak allowance scale x extra contrast allowance. -> research/claude_h10_indep.json"""
import candidate_ref as cr
from candidate_ref import Controls, spatial
from eval_global import run
import torch
from native_baselines import Setting, batch
def orig(x):
    return batch(Setting("Original Acuity", (1.0,)), torch.cat((x, torch.ones_like(x[:, :1])), 1))[:, :3].to(x.device)
base = cr.FITS[False]
def hq(s, p, m):
    fit = base[:8] + (base[8] * p,) + base[9:]
    def fn(x):
        cr.FITS[False] = fit
        try: return spatial(x, Controls(strength=s, margin=m), False)
        finally: cr.FITS[False] = base
    return fn
cands = {"Original 1.0": orig}
for s in (0.8, 1.2, 1.6, 2.0, 2.5):
    for p in (1.0, 0.0):
        for m in (0.0, 0.025):
            cands[f"HQ s{s} p{p} m{m}"] = hq(s, p, m)
run("indep", 0, cands, out="research/claude_h10_indep.json")
