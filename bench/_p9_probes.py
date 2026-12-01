import json, torch, candidate_ref as cr
from candidate_ref import Controls, spatial
from restoration_probes import noise_probes, texture_probes, amplitude, signal_std
from exp_spatial import edge_stats
from common import q8
from methods import luma
import p9_proto as pp
noise = noise_probes(); rows, waves, target, tex_src = texture_probes(); tt = amplitude(target, waves)
cr.ADAPTIVE = 1; cr.BAND = None  # P8 terms; P9 comes from p9_proto
C = {}
for s in (0.8, 1.6, 2.4, 4.0): C[f"P8 HQ s{s}"] = (lambda s: lambda x: spatial(x, Controls(strength=s), False))(s)
for S in (0.8, 1.2, 1.6): C[f"P9 S{S}"] = (lambda S: lambda x: pp.p9(x, S))(S)
for a in (1.0, 1.5): C[f"B9 a{a}"] = (lambda a: lambda x: pp.band(x, a=a, q=0.2))(a)
out = {}
for key, fn in C.items():
    with torch.no_grad():
        g = [signal_std(q8(fn(n[None]))[0], luma) / signal_std(n, luma) for k, l, s, n in noise if k == "luma"]
        amp = (amplitude(q8(fn(tex_src)), waves) / tt).tolist()
        e = edge_stats(fn)
    out[key] = {**e, "noise_gain": max(g), "tex": [round(a, 3) for (c, o), a in zip(rows, amp) if o == "horizontal"]}
    print(f"{key:14s} width {e['width_px']:.2f} over {e['overshoot_pct']:.2f} under {e['undershoot_pct']:.2f} ring {e['ring_rms_pct']:.3f} halo {e['halo_width_px']:.2f} rmse {e['edge_rmse_pct']:.2f} | ng {max(g):.3f} | tex {out[key]['tex']}", flush=True)
json.dump(out, open("research/claude_p9_probes.json", "w"), indent=1)
