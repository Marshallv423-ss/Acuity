"""GPU parity of the experimental P17j shader (bench/experimental/AcuityP17j.fx = P17h + shock step + D8 Strength ramp +
SDR chroma term) against its mirror p17_sets.set_cbj5 (CB j5), generalised to every control: HQ band term = D7 (local
tensor, cap 1.25) + 0.5 x (shock_term5 - band); D8 weight = ramp(Strength 1.2 -> 2.0) x fade(m 1.6 -> 1.2); chroma term
0.5 x Strength, weighted by clamp((m - 1.0) / 0.4), SDR only, skipped in debug views. Fast = P16 Fast. Cases, inputs and
allowance as _p17c_parity.py. Negative control: HQ against the P17h mirror (none of the three terms).
usage: python _p17j_parity.py AcuityP17j.fx out.json"""
import json, sys
from pathlib import Path
import torch
import candidate_gpu as cg
import candidate_ref as cr
from candidate_ref import Controls, spatial
import _p9_pareto as pp
import p17_sets as p

cr.BAND = pp.SHIP_BAND
if len(sys.argv) > 1: cg.CANDIDATE = Path(sys.argv[1]).resolve()
D7 = p.local_tensor(p.tangent_capped(cap=1.25)); SH = p.shock_term5(); DHP = p.local_tensor(p.tangent_map(taps=((2.0, 0.2),), power=4.0))
HP = lambda y: D7(y) + 0.5 * (SH(y) - cr.band_highpass(y, pp.SHIP_BAND[2]))
controls = (Controls(), Controls(preset=2), Controls(preset=4), Controls(strength=0.4), Controls(strength=1.2),
            Controls(strength=1.6), Controls(strength=2.4), Controls(strength=4.0),
            Controls(strength=3, stability=0, margin=0.20, floor=0.05), Controls(strength=2.4, debug=5))


def mirror(image, params, fast, space, full):
    if fast: return spatial(image, params, fast, space)
    S = cr.effective(params)[0]
    m = cr.regional(image, space)[0]
    r = min(1.0, max(0.0, (S - 1.2) / 0.8)) if full else 0.0
    wd = (r if full else 1.0) * ((1.6 - m) / 0.4).clamp(0, 1)
    cr.BAND_HP = HP if full else D7
    cr.DETAIL_HP = lambda y, d: d + wd * (DHP(y, d) - d)
    try: o = spatial(image, params, fast, space)
    finally: cr.BAND_HP, cr.DETAIL_HP = None, None
    if full and space == 1 and params.debug == 0:
        wch = ((m - 1.0) / 0.4).clamp(0, 1)
        t2 = cr.effective(params)[2] ** 2 + cr.scale_map(image, space)[1] ** 2  # P19: grain / noise-floor support
        o = torch.cat(((o[:, :3] + wch * p.chroma_term(0.5, S, t2)(image)).clamp(0, 1), o[:, 3:]), 1)
    return o


if __name__ == "__main__":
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
                    dd = (actual - reference)[:, :3].abs()
                    cases.append({"width": w, "height": h, "fast": fast, "space": space, "control": vars(params), "max_abs": dd.max().item(),
                                  "mean_abs": dd.mean().item(), "allowed": allowed, "vs_p17h_mirror": (actual - control).abs().max().item()})
    bad = [c for c in cases if c["max_abs"] > c["allowed"]]
    neg = [c for c in cases if not c["fast"] and c["width"] > 1 and c["control"]["debug"] == 0]
    print(len(cases), "cases,", len(bad), "over allowance; max by space", {s: round(max(c["max_abs"] for c in cases if c["space"] == s), 6) for s in (1, 2, 3, 4)})
    for c in bad: print("  over:", c["width"], "fast" if c["fast"] else "HQ", "space", c["space"], c["control"]["strength"], c["control"]["preset"],
                        f"max {c['max_abs'] * 255:.3f} codes > {c['allowed'] * 255:.3f}, mean {c['mean_abs'] * 255:.4f}")
    print("negative control (P17h mirror, HQ) over allowance in", sum(c["vs_p17h_mirror"] > c["allowed"] for c in neg), "of", len(neg))
    Path(sys.argv[2]).write_text(json.dumps(cases, indent=1))
