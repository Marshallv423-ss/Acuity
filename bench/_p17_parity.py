"""GPU parity of the experimental P17a shader (SPg: peak-gated, Strength-proportional limiter allowance) against the
mirror with candidate_ref.LIMIT_SP = (0.8, p, True). HQ and Fast, all colour spaces, Strengths across the slider and
presets; same allowance as candidate_gpu.validate(). A negative control (mirror without SPg) must fail at S > 0.8.
usage: python _p17_parity.py variant.fx out.json [p=1.0]"""
import json, sys
from pathlib import Path
import torch
import candidate_gpu as cg
import candidate_ref as cr
from candidate_ref import Controls, spatial
import _p9_pareto as pp

cr.BAND = pp.SHIP_BAND
cg.CANDIDATE = Path(sys.argv[1]).resolve()
P = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
controls = (Controls(), Controls(preset=2), Controls(preset=4), Controls(strength=1.2), Controls(strength=1.6),
            Controls(strength=2.4), Controls(strength=4.0), Controls(strength=3, stability=0, margin=0.20, floor=0.05),
            Controls(strength=2.4, debug=5))
cases, neg = [], []
for w, h in ((131, 97), (1, 17)):
    imgs = cg.calibration_inputs(w, h)
    for fast in (False, True):
        for space in (1, 2, 3, 4):
            image = imgs[0 if w == 1 else 1].clone()
            if space == 2: image[:, :3] = 20 * image[:, :3] - 4
            elif space in (3, 4): image[:, :3] = cg.encode_hdr(image[:, :3].pow(3) * 0.22, space)
            floor = 2e-4 if space == 3 else (0.002 if space == 2 else 1e-5)
            for params in controls:
                actual = cg.draw_sequence(image, [(params, 1, 16.7)], fast, space)
                cr.LIMIT_SP = (0.8, P, True)
                reference = spatial(image, params, fast, space)
                cr.LIMIT_SP = None
                control = spatial(image, params, fast, space)
                change = torch.nan_to_num(reference[:, :3] - image[:, :3], 0, 0, 0).abs().max().item()
                allowed = floor + 3e-3 * change
                if params.debug >= 4: allowed = max(allowed, 2 / 255)
                d = (actual - reference).abs().max().item(); dn = (actual - control).abs().max().item()
                cases.append({"width": w, "fast": fast, "space": space, "control": vars(params), "max_abs": d, "allowed": allowed,
                              "vs_p16_mirror": dn})
bad = [c for c in cases if c["max_abs"] > c["allowed"]]
sep = [c for c in cases if c["control"]["strength"] > 0.8 and c["control"]["preset"] == 0 and c["width"] > 1 and c["vs_p16_mirror"] > c["allowed"]]
print(len(cases), "cases,", len(bad), "over allowance; max by space", {s: round(max(c["max_abs"] for c in cases if c["space"] == s), 6) for s in (1, 2, 3, 4)})
print("negative control (P16 mirror) over allowance in", len(sep), "of", sum(1 for c in cases if c["control"]["strength"] > 0.8 and c["control"]["preset"] == 0 and c["width"] > 1), "S>0.8 cases")
Path(sys.argv[2]).write_text(json.dumps(cases, indent=1))
sys.exit(1 if bad else 0)
