"""P9 vs P8 motion stability on val, 60 FPS, torch mirrors (settings-change scenario uses fixed settings)."""
import json, sys, torch, lpips, numpy as np
import candidate_ref as cr
from candidate_ref import Controls, spatial
from common import DEV, q8
from temporal_data import SCENARIOS, make_sequence
from temporal_trials import errors
import p9_proto as pp
cr.ADAPTIVE = 1; cr.BAND = None  # P8 terms; P9 comes from p9_proto
lp = lpips.LPIPS(net="alex", verbose=False).eval().to(DEV)
M = {"Input": None,
     "P8 s0.8": lambda x: spatial(x, Controls(), False), "P8 s2.4": lambda x: spatial(x, Controls(strength=2.4), False),
     "P9 S0.8": lambda x: pp.p9(x, 0.8, nfm=3), "P9 S1.6": lambda x: pp.p9(x, 1.6, nfm=3)}
rep = {}
for name in SCENARIOS:
    seq = make_sequence(name, "val", 60, count=3, size=160)
    rep[name] = {}
    for k, fn in M.items():
        with torch.no_grad():
            fr = seq.frames if fn is None else [q8(fn(f)) for f in seq.frames]
            e = errors(fr, fr, seq, lp)
        rep[name][k] = {a: e[a] for a in ("motion_compensated", "flicker", "lpips") if a in e}
    print(name, {k: round(v["motion_compensated"], 3) for k, v in rep[name].items()}, flush=True)
mean = {k: {a: float(np.mean([rep[n][k][a] for n in rep])) for a in rep[SCENARIOS[0]][k]} for k in M}
print("MEAN", json.dumps(mean, indent=0))
json.dump({"scenarios": rep, "mean": mean}, open("research/claude_p9_motion_val.json", "w"), indent=1)
