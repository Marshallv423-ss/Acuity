"""GPU parity of ACUITY_LITE_FAST_BAND=1 (H25) against the mirror with candidate_ref.LITE_KERNEL set (scRGB keeps the
5x5 point kernel in both). Same cases and allowance as candidate_gpu.validate() for Lite.
usage: python _fastband_parity.py variant.fx out.json"""
import json, sys
from pathlib import Path
import torch
import candidate_gpu as cg
import candidate_ref as cr
from candidate_ref import Controls, spatial
import _p9_pareto as pp
cr.BAND = pp.SHIP_BAND
cg.CANDIDATE = Path(sys.argv[1]).resolve()
import numpy as np
def pinwheel(p, q, b, g):
    K = np.zeros((5, 5)); K[2, 2] = 1 - b - g
    for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1)): K[y + 2, x + 2] += b / 4
    for px, py in ((p, q), (-q, p), (-p, -q), (q, -p)):
        x0, y0 = int(np.floor(px)), int(np.floor(py)); fx, fy = px - x0, py - y0
        for dx, dy, w in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
            K[y0 + dy + 2, x0 + dx + 2] += g * w / 4
    return K
cr.LITE_KERNEL = pinwheel(0.125, 1.25, -0.7301, 1.3413)
cases = []
controls = (Controls(), Controls(preset=2), Controls(preset=5), Controls(strength=0), Controls(strength=3, stability=0, margin=0.20, floor=0.05), Controls(debug=1))
for w, h in ((131, 97), (1, 17)):
    imgs = cg.calibration_inputs(w, h)
    for space in (1, 2, 3, 4):
        image = imgs[0 if w == 1 else 1].clone()
        if space == 2:
            image[:, :3] = 20 * image[:, :3] - 4
        elif space in (3, 4):
            image[:, :3] = cg.encode_hdr(image[:, :3].pow(3) * 0.22, space)
        floor = 2e-4 if space == 3 else (0.002 if space == 2 else 1e-5)
        for params in controls:
            actual = cg.draw_sequence(image, [(params, 1, 16.7)], 2, space)
            reference = spatial(image, params, 2, space)
            d = (actual - reference).abs()
            change = torch.nan_to_num(reference[:, :3] - image[:, :3], 0, 0, 0).abs().max().item()
            r = {"width": w, "space": space, "control": vars(params), "max_abs": d.max().item(), "allowed": floor + 3e-3 * change}
            cases.append(r)
bad = [c for c in cases if c["max_abs"] > c["allowed"]]
print(len(cases), "cases,", len(bad), "over allowance; max by space", {s: max(c["max_abs"] for c in cases if c["space"] == s) for s in (1, 2, 3, 4)})
Path(sys.argv[2]).write_text(json.dumps(cases, indent=1))
sys.exit(1 if bad else 0)
