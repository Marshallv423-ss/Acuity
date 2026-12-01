"""P11 Lite probes (edge, flat-noise gain, texture amplitude): P11 Lite (mirror with BAND) vs P10 Lite and HQ. -> research/claude_p11_probes.json"""
import json, torch, candidate_ref as cr
from candidate_ref import Controls, spatial
from restoration_probes import noise_probes, texture_probes, amplitude, signal_std
from exp_spatial import edge_stats
from common import q8
from methods import luma
noise = noise_probes(); rows, waves, target, tex_src = texture_probes(); tt = amplitude(target, waves)
cr.ADAPTIVE = 1; SHIP = cr.BAND
def run(fast, S, band, stab=0.73):
    def f(x):
        cr.BAND = SHIP if band else None
        try: return spatial(x, Controls(strength=S, stability=stab), fast)
        finally: cr.BAND = SHIP
    return f
C = {}
for S in (0.8, 1.6, 4.0):
    C[f"P11 Lite S{S}"] = run(2, S, True); C[f"P10 Lite S{S}"] = run(2, S, False)
for st in (0.0, 1.0): C[f"P11 Lite prot{st}"] = run(2, 0.8, True, st)
C["P11 HQ S0.8"] = run(0, 0.8, True)
out = {}
for key, fn in C.items():
    with torch.no_grad():
        g = [signal_std(q8(fn(n[None]))[0], luma) / signal_std(n, luma) for k, l, s, n in noise if k == "luma"]
        amp = (amplitude(q8(fn(tex_src)), waves) / tt).tolist()
        e = edge_stats(fn)
    out[key] = {**e, "noise_gain": max(g), "tex": [round(a, 3) for (c, o), a in zip(rows, amp) if o == "horizontal"]}
    print(f"{key:16s} width {e['width_px']:.2f} over {e['overshoot_pct']:.2f} ring {e['ring_rms_pct']:.3f} halo {e['halo_width_px']:.2f} rmse {e['edge_rmse_pct']:.2f} | ng {max(g):.3f} | tex {out[key]['tex']}", flush=True)
json.dump(out, open("research/claude_p11_probes.json", "w"), indent=1)
