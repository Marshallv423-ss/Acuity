"""P17h GPU parity where the S2 softness fade is active (regional m > 1.2): SRGD input tiles (bicubic 2x, very soft),
which the calibration images of _p17c_parity.py never reach. Compares the P17h build with the s2 mirror, and reports
how far P17h differs from P17g there (the fade must change the output).
usage: python _p17h_soft_parity.py P17h.fx P17g.fx out.json"""
import json, sys
from pathlib import Path
import torch
import candidate_gpu as cg
import candidate_ref as cr
from candidate_ref import Controls, spatial
import _p9_pareto as pp
import p17_sets as p
import srgd_data

cr.BAND = pp.SHIP_BAND
H, G, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3]
HP, DHP = p.local_tensor(p.tangent_capped(cap=1.25)), p.local_tensor(p.tangent_map(taps=((2.0, 0.2),), power=4.0))


def mirror(image, params, fade):
    dhp = DHP
    if fade:
        wd = ((1.6 - cr.regional(image, 1)[0]) / 0.4).clamp(0, 1)
        dhp = lambda y, d: d + wd * (DHP(y, d) - d)
    cr.BAND_HP, cr.DETAIL_HP = HP, dhp
    try: return spatial(image, params, False, 1)
    finally: cr.BAND_HP, cr.DETAIL_HP = None, None


def gpu(fx, image, params):
    cg.CANDIDATE = fx
    return cg.draw_sequence(image, [(params, 1, 16.7)], False, 1)


rows = []
for key, d, _ in srgd_data.load():
    for i in (0, d.shape[0] // 2):
        x = d[i:i + 1, :, :256, :256]
        image = torch.cat((x, torch.ones_like(x[:, :1])), 1)
        m = cr.regional(image, 1)[0]
        for params in (Controls(), Controls(strength=2.4)):
            h, g = gpu(H, image, params), gpu(G, image, params)
            ref = mirror(image, params, True)
            dd = (h - ref)[:, :3].abs()
            change = (ref[:, :3] - image[:, :3]).abs().max().item()
            rows.append({"tile": f"{key}#{i}", "strength": params.strength, "m_min": float(m.min()), "m_max": float(m.max()),
                         "max_abs": dd.max().item(), "mean_abs": dd.mean().item(), "allowed": 1e-5 + 3e-3 * change,
                         "frac_over_half_code": float((dd > 0.5 / 255).float().mean()),
                         "p17h_vs_p17g_max": (h - g)[:, :3].abs().max().item(),
                         "mirror_fade_vs_nofade_max": (ref - mirror(image, params, False))[:, :3].abs().max().item()})
            r = rows[-1]
            print(f"{r['tile']:28s} S{r['strength']} m {r['m_min']:.2f}-{r['m_max']:.2f} | gpu-mirror max {r['max_abs']:.6f} "
                  f"(allow {r['allowed']:.6f}) mean {r['mean_abs']:.2e} | P17h-P17g max {r['p17h_vs_p17g_max']:.4f} "
                  f"| mirror fade effect {r['mirror_fade_vs_nofade_max']:.4f}")
json.dump(rows, open(OUT, "w"), indent=1)
print("over allowance:", sum(r["max_abs"] > r["allowed"] for r in rows), "of", len(rows))
