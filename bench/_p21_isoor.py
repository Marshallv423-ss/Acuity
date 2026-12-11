"""P21: compare B with A at matched overshoot (out-of-range excess) instead of matched g_mid: for each A Strength,
interpolate B's metrics over Strength to A's oor. usage: python _p21_isoor.py sets.json"""
import json, sys
import numpy as np
d = json.load(open(sys.argv[1]))
for split, rows in d.items():
    if not isinstance(rows, dict) or "A S0.8" not in rows: continue
    S = sorted({float(k.split("S")[1]) for k in rows if k.startswith("A ")})
    A = {k: np.array([np.mean(rows[f"A S{s}"][k]) for s in S]) for k in ("lpips", "dists", "out_of_range", "g_mid", "detail_rmse")}
    B = {k: np.array([np.mean(rows[f"B S{s}"][k]) for s in S]) for k in A}
    out = []
    for i, s in enumerate(S):
        o = A["out_of_range"][i]
        if not (B["out_of_range"].min() <= o <= B["out_of_range"].max()): continue
        order = np.argsort(B["out_of_range"])
        f = lambda k: np.interp(o, B["out_of_range"][order], B[k][order])
        out.append(f"S{s}: LP {100*(f('lpips')/A['lpips'][i]-1):+.2f}% DI {100*(f('dists')/A['dists'][i]-1):+.2f}% gmid {A['g_mid'][i]:.3f}->{f('g_mid'):.3f}")
    print(f"{split:13s}", " | ".join(out))
