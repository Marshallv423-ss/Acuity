"""P19 GPU parity where the chroma term is active (regional m > 1): SRGD input tiles (bicubic 2x, soft), which the
calibration images of _p17j_parity.py never reach. Production Acuity.fx (SDR, HQ) vs the _p17j_parity mirror (P18 terms
+ P19 chroma grain support), at Grain protection 0 and 0.05; also reports the chroma support's effect in the mirror
(mirror with vs without the support), which must be non-zero where Grain protection > 0.
usage: python _p19_soft_parity.py ../Acuity.fx out.json"""
import json, sys
from pathlib import Path
import torch
import candidate_gpu as cg
import candidate_ref as cr
from candidate_ref import Controls
import p17_sets as p
import srgd_data
import _p17j_parity as pj

cg.CANDIDATE = Path(sys.argv[1]).resolve()
rows = []
for key, d, _ in srgd_data.load():
    for i in (0, d.shape[0] // 2):
        x = d[i:i + 1, :, :256, :256]
        image = torch.cat((x, torch.ones_like(x[:, :1])), 1)
        m = cr.regional(image, 1)[0]
        for params in (Controls(), Controls(strength=2.4), Controls(strength=2.4, grain=0.05)):
            actual = cg.draw_sequence(image, [(params, 1, 16.7)], False, 1)
            ref = pj.mirror(image, params, False, 1, True)
            old = p.chroma_term
            p.chroma_term = lambda lam, S, t2=None: old(lam, S)  # P18 chroma (no support)
            try: ref18 = pj.mirror(image, params, False, 1, True)
            finally: p.chroma_term = old
            dd = (actual - ref)[:, :3].abs()
            change = (ref[:, :3] - image[:, :3]).abs().max().item()
            rows.append({"tile": f"{key}#{i}", "strength": params.strength, "grain": params.grain, "m_max": float(m.max()),
                         "max_abs": dd.max().item(), "mean_abs": dd.mean().item(), "allowed": 1e-5 + 3e-3 * change,
                         "support_effect_max": (ref - ref18)[:, :3].abs().max().item()})
            r = rows[-1]
            print(f"{r['tile']:28s} S{r['strength']} grain {r['grain']} m_max {r['m_max']:.2f} | gpu-mirror max {r['max_abs']:.6f} "
                  f"(allow {r['allowed']:.6f}) | support effect {r['support_effect_max']:.5f}", flush=True)
json.dump(rows, open(sys.argv[2], "w"), indent=1)
print("over allowance:", sum(r["max_abs"] > r["allowed"] for r in rows), "of", len(rows))
