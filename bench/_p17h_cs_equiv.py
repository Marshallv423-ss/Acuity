"""P17h_cs (compute pre-pass, ACUITY_TANGENT_CS=1) vs P17h (pixel pre-pass): GPU output difference in 8-bit codes on the
first real frames of _equiv_gpu.frames(), HQ default at S 0.8 / 2.4 / 4. Rows: (frame, Strength, max, share > 0.5 code, mean).
usage: python _p17h_cs_equiv.py out.json"""
import sys, json
import numpy as np
from candidate_ref import Controls
import _equiv_gpu as e

A, B = r"ext/p17builds/AcuityP17h.fx", r"ext/p17builds/AcuityP17h_cs.fx"
rows = []
for i, img in enumerate(e.frames()):
    if i >= 6:
        break
    for S in (0.8, 2.4, 4.0):
        ctl = Controls(strength=S)
        a = e.render(img, A, False, False, 1, ctl)[..., :3]
        b = e.render(img, B, False, False, 1, ctl)[..., :3]
        d = np.abs(a - b) * 255
        rows.append((i, S, float(d.max()), float((d > 0.5).mean()), float(d.mean())))
        print(rows[-1], flush=True)
json.dump(rows, open(sys.argv[1], "w"))
print("max codes", max(r[2] for r in rows), "max share >0.5 code", max(r[3] for r in rows))
