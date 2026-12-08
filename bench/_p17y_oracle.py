"""Y1 headroom diagnostic on Arm NSS output (spent for evaluation by the pre-registered run; used here as development
data only). Fits, IN-SAMPLE on all accepted arm_nss tiles, the MSE-optimal luma correction (ref - in) as
- a global D4-symmetric 7x7 kernel ("LS global"), and
- a structure-hashed 5x5 kernel (8 orientations x 3 coherence x 3 strength, RAISR-style; "LS hashed"),
then registers set "yo": P16 baselines plus each oracle at gains a (a x fitted correction) to sweep intensity, so the
matched-intensity comparison shows how much a linear / structure-adaptive linear sharpener could gain over P16 at
most on this scene. In-sample = an upper bound, not a candidate.
usage: python _p17y_oracle.py research/claude_p17y_oracle_<split>.json [split]   (default split arm_nss; the fit is
in-sample over all families of the split)"""
import sys
import torch
import ng_proto as ng
import ng_sets
from ng_sets import baselines
from _p9_pareto import data

GAINS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0)
FIT = {}
SPLIT = ["arm_nss"]


@torch.inference_mode()
def fit():
    h = ng.raisr_hash()
    g = ng.LSFit(3, 1, "d4"); hs = ng.LSFit(2, h.buckets, "point")
    for _, x, r in data(SPLIT[0]):
        for k in range(x.shape[0]):
            g.add(x[k:k + 1], r[k:k + 1]); hs.add(x[k:k + 1], r[k:k + 1], h)
    FIT.update(h=h, g=(torch.tensor(g.solve()[0], dtype=torch.float32), g.orbits),
               hs=(torch.tensor(hs.solve(1e-3), dtype=torch.float32), hs.orbits))


def ls_global(a):
    def f(x):
        w, orb = FIT["g"]; y = ng.ylum(x)
        F = ng.orbit_features(y, orb, 3)
        return ng.apply_luma(x, a * (F * w.to(x.device)[None, :, None, None]).sum(1, keepdim=True))
    return f


def ls_hashed(a):
    def f(x):
        w, orb = FIT["hs"]; y = ng.ylum(x)
        F = ng.orbit_features(y, orb, 2); idx = FIT["h"](y)
        W = w.to(x.device)[idx].permute(0, 3, 1, 2)  # (n, k, H, W)
        return ng.apply_luma(x, a * (F * W).sum(1, keepdim=True))
    return f


def set_yo():
    if not FIT: fit()
    c = baselines({})
    for a in GAINS:
        c[f"LS global a{a}"] = ls_global(a); c[f"LS hashed a{a}"] = ls_hashed(a)
    return c


ng_sets.SETS["yo"] = set_yo

if __name__ == "__main__":
    import _ng_eval
    if len(sys.argv) > 2: SPLIT[0] = sys.argv[2]
    _ng_eval.main(SPLIT[0], sys.argv[1], "yo")
