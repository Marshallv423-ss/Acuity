import math, torch
from candidate_ref import Controls, spatial
from exp_spatial import score, fmt
from global_strength import frame_r1
def make(k, r0, lo, hi, form):
    def fn(x):
        r1 = frame_r1(x); out = []
        for i in range(x.shape[0]):
            d = r1[i].item() - r0
            m = math.exp(k * d) if form == "exp" else 1 + k * d
            out.append(spatial(x[i:i+1], Controls(strength=0.8 * min(max(m, lo), hi)), False))
        return torch.cat(out)
    return fn
for cfg in [(4,.45,.7,2.5,"lin"),(4,.45,.85,2.5,"lin"),(5,.45,.7,3.0,"lin"),(6,.45,.6,3.0,"exp"),(8,.45,.6,3.5,"exp"),(6,.42,.6,3.0,"exp"),(8,.47,.6,4.0,"exp")]:
    print(fmt(str(cfg), score(make(*cfg), "train")), flush=True)
