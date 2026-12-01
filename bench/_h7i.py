"""Same operating points on the independent Kodak+Urban100 set: P7 HQ/Lite at several strengths. -> research/claude_h7_indep.json"""
import torch
from candidate_ref import Controls, spatial
from native_baselines import Setting, batch
from eval_global import run
def orig(x):
    y = batch(Setting("Original Acuity", (1.0,)), torch.cat((x, torch.ones_like(x[:, :1])), 1))[:, :3]
    return y.to(x.device)
cands = {"input": lambda x: x, "Original 1.0": orig}
for s in (0.8, 1.2, 1.6, 2.0):
    cands[f"HQ s{s}"] = (lambda v: (lambda x: spatial(x, Controls(strength=v), False)))(s)
for s in (1.2, 1.6):
    cands[f"Lite s{s}"] = (lambda v: (lambda x: spatial(x, Controls(strength=v), 2)))(s)
run("indep", 0, cands, out="research/claude_h7_indep.json")
