"""GPU parity of the experimental P17c shader (tangent-smoothed band term + SPg limiter) against the mirror:
HQ = p17_sets.tangent_multi(1.0, ((3.0, 0.33),), 2.0) as candidate_ref.BAND_HP with LIMIT_SP = (0.8, 1.0, True);
Fast has no tangent pass (P17a mirror). All colour spaces, Strengths across the slider, presets, a debug view;
same allowance as candidate_gpu.validate(). Negative control: HQ against the P17a mirror (no tangent smoothing).
usage: python _p17c_parity.py variant.fx out.json [d7|d9|d10|s2]
"d7": the build is P17d + cap (ACUITY_LIMIT_GROW=0, ACUITY_TANGENT_CAP=125); mirror tangent_capped(cap=1.25), no SPg.
"d9": the build is P17e (d7 plus ACUITY_TANGENT_DETAIL=1); mirror adds DETAIL_HP = tangent_map(taps=((2.0, 0.2),), power=4.0).
"d10": the build is P17f (d9 plus ACUITY_TANGENT_LOCAL=1); mirror as d9 with p17_sets.local_tensor (3x3 binomial tensor).
"s2": the build is P17h (P17g plus ACUITY_TANGENT_DETAIL_FADE=1); mirror as d10 with the D8 weight faded by regional softness m 1.2 -> 1.6."""
import json, sys
from pathlib import Path
import torch
import candidate_gpu as cg
import candidate_ref as cr
from candidate_ref import Controls, spatial
import _p9_pareto as pp
import p17_sets as p

cr.BAND = pp.SHIP_BAND
cg.CANDIDATE = Path(sys.argv[1]).resolve()
MODE = sys.argv[3] if len(sys.argv) > 3 else ""
D7 = MODE in ("d7", "d9", "d10", "s2")
DHP = p.tangent_map(taps=((2.0, 0.2),), power=4.0) if MODE in ("d9", "d10", "s2") else None
HP = p.tangent_capped(cap=1.25) if D7 else p.tangent_multi(1.0, ((3.0, 0.33),), 2.0)
if MODE in ("d10", "s2"): HP, DHP = p.local_tensor(HP), p.local_tensor(DHP)
controls = (Controls(), Controls(preset=2), Controls(preset=4), Controls(strength=0.4), Controls(strength=1.2),
            Controls(strength=2.4), Controls(strength=4.0), Controls(strength=3, stability=0, margin=0.20, floor=0.05),
            Controls(strength=2.4, debug=5))


def mirror(image, params, fast, space, tangent):
    cr.LIMIT_SP, cr.BAND_HP = (None if D7 else (0.8, 1.0, True)), (HP if tangent and not fast else None)
    dhp = DHP
    if MODE == "s2" and DHP is not None:
        wd = ((1.6 - cr.regional(image, space)[0]) / 0.4).clamp(0, 1)
        dhp = lambda y, d: d + wd * (DHP(y, d) - d)
    cr.DETAIL_HP = dhp if tangent and not fast else None
    try: return spatial(image, params, fast, space)
    finally: cr.LIMIT_SP, cr.BAND_HP, cr.DETAIL_HP = None, None, None


cases = []
for w, h in ((131, 97), (1, 17), (64, 48)):
    imgs = cg.calibration_inputs(w, h)
    for fast in (False, True):
        for space in (1, 2, 3, 4):
            image = imgs[0 if w == 1 else 1].clone()
            if space == 2: image[:, :3] = 20 * image[:, :3] - 4
            elif space in (3, 4): image[:, :3] = cg.encode_hdr(image[:, :3].pow(3) * 0.22, space)
            floor = 2e-4 if space == 3 else (0.002 if space == 2 else 1e-5)
            for params in controls:
                actual = cg.draw_sequence(image, [(params, 1, 16.7)], fast, space)
                reference = mirror(image, params, fast, space, True)
                control = mirror(image, params, fast, space, False)
                change = torch.nan_to_num(reference[:, :3] - image[:, :3], 0, 0, 0).abs().max().item()
                allowed = floor + 3e-3 * change
                if params.debug >= 4: allowed = max(allowed, 2 / 255)
                d = (actual - reference).abs().max().item(); dn = (actual - control).abs().max().item()
                cases.append({"width": w, "height": h, "fast": fast, "space": space, "control": vars(params), "max_abs": d,
                              "allowed": allowed, "vs_p17a_mirror": dn})
bad = [c for c in cases if c["max_abs"] > c["allowed"]]
neg = [c for c in cases if not c["fast"] and c["width"] > 1 and c["control"]["debug"] < 4]
print(len(cases), "cases,", len(bad), "over allowance; max by space", {s: round(max(c["max_abs"] for c in cases if c["space"] == s), 6) for s in (1, 2, 3, 4)})
for c in bad: print("  over:", c["width"], "fast" if c["fast"] else "HQ", "space", c["space"], c["control"]["strength"], c["control"]["preset"], round(c["max_abs"], 6), ">", round(c["allowed"], 6))
print("negative control (P17a mirror, HQ) over allowance in", sum(c["vs_p17a_mirror"] > c["allowed"] for c in neg), "of", len(neg))
Path(sys.argv[2]).write_text(json.dumps(cases, indent=1))
sys.exit(1 if bad else 0)
