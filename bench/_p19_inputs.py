"""P19 H2, per input: does a change of coherence, shock side or restoration confidence that the history match cannot
see leave a stale correction? Stimulus: the sparse-sparkle sequences of _p19_blind.py (FH6, Dawnwalker; 16 frames).
Maps per frame from the shader itself (AcuityP19x.fx debug view, pixel path; P18 pre-pass and terms = production's):
coherence (X_DBG=1), shock side (X_DBG=2), restoration confidence (DebugView 2). Output from production Acuity.fx
(temporal, Stability 0.65; compute = its own spatial result).
Pixels considered: frames 4-15 whose 21 matched samples (centre, 1 px and 2 px crosses, 1 px diagonals, 3 px cross;
the production match) did not change, so history is fully accepted there. Per input, the pixels where it changed
(coherence or confidence by > 0.05, shock side flipped) and, as the reference, those where none of the three changed:
  spatial_change |spatial_t - spatial_{t-1}|, error |temporal_t - spatial_t| (codes; mean / p99), share of pixels.
usage: python _p19_inputs.py out.json"""
import json, sys
from pathlib import Path
import numpy as np
import _p19 as q
from _p19_blind import sequence, hit, sym, N, W0
from candidate_ref import Controls

FINAL = (Path(__file__).resolve().parent.parent / "Acuity.fx").resolve()
MATCH21 = [(0, 0), (0, 1), (1, 0), (0, 2), (2, 0), (1, 1), (0, 3), (3, 0)]


def main(out):
    fr = q.frames8()
    coh_sh, shock_sh = q.variant(X_DBG=1), q.variant(X_DBG=2)
    res = {}
    for bname, a in {"fh6": fr[0], "dawnwalker": fr[3][:, :480, :640]}.items():
        x = sequence(a)
        xi = x.permute(0, 2, 3, 1).numpy()
        for S in (0.8, 2.0):
            dbg = Controls(strength=S, debug=2)
            coh = q.run(x, coh_sh, "ps", S, ctl=dbg)[..., 0]
            sho = q.run(x, shock_sh, "ps", S, ctl=dbg)[..., 0] > 0.5
            con = q.run(x, q.P19X, "ps", S, ctl=dbg)[..., 0]
            tmp, spa = q.run(x, FINAL, "t", S), q.run(x, FINAL, "cs", S)
            groups = {"coherence": [], "shock_side": [], "confidence": [], "none": []}
            ch, er = {k: [] for k in groups}, {k: [] for k in groups}
            for t in range(W0, N):
                changed = np.abs(xi[t] - xi[t - 1]).max(-1) > 0
                free = ~hit(changed, sym(MATCH21))
                m = {"coherence": np.abs(coh[t] - coh[t - 1]) > 0.05, "shock_side": sho[t] != sho[t - 1],
                     "confidence": np.abs(con[t] - con[t - 1]) > 0.05}
                m["none"] = ~(m["coherence"] | m["shock_side"] | m["confidence"])
                c = np.abs(spa[t] - spa[t - 1]).max(-1) * 255
                e = np.abs(tmp[t] - spa[t]).max(-1) * 255
                for k in groups:
                    sel = free & m[k]
                    groups[k].append(int(sel.sum())); ch[k].append(c[sel]); er[k].append(e[sel])
            row = {}
            for k in groups:
                cc, ee = np.concatenate(ch[k]), np.concatenate(er[k])
                row[k] = {"pixels": int(cc.size), "spatial_change_mean": float(cc.mean()) if cc.size else 0.0,
                          "spatial_change_p99": float(np.percentile(cc, 99)) if cc.size else 0.0,
                          "error_mean": float(ee.mean()) if ee.size else 0.0, "error_p99": float(np.percentile(ee, 99)) if ee.size else 0.0}
            res[f"{bname} S{S}"] = row
            print(f"{bname} S{S}", " | ".join(f"{k} n{v['pixels']} ch {v['spatial_change_mean']:.3f}/{v['spatial_change_p99']:.2f} err {v['error_mean']:.3f}/{v['error_p99']:.2f}" for k, v in row.items()), flush=True)
            json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
