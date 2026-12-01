import json, torch, candidate_ref as cr
from candidate_ref import Controls, spatial
from restoration_probes import noise_probes, texture_probes, amplitude, signal_std
from exp_spatial import edge_stats
from common import q8
from methods import luma
noise = noise_probes(); rows, waves, target, tex_src = texture_probes(); tt = amplitude(target, waves)
out = {}
for name, fast in (("HQ", False), ("Fast", True), ("Lite", 2)):
    for ad in (False, True):
        for preset in (0, 2):
            cr.ADAPTIVE = ad
            fn = lambda x: spatial(x, Controls(preset=preset), fast)
            g = [signal_std(q8(fn(n[None]))[0], luma) / signal_std(n, luma) for k, l, s, n in noise if k == "luma"]
            amp = (amplitude(q8(fn(tex_src)), waves) / tt).tolist()
            e = edge_stats(fn)
            key = f"{name} {'P5' if ad else 'fixed'} preset{preset}"
            out[key] = {**e, "noise_gain": max(g), "tex": [round(a, 3) for (c, o), a in zip(rows, amp) if o == "horizontal"]}
            print(f"{key:22s} width {e['width_px']:.2f} over {e['overshoot_pct']:.2f} under {e['undershoot_pct']:.2f} ring {e['ring_rms_pct']:.3f} halo {e['halo_width_px']:.2f} rmse {e['edge_rmse_pct']:.2f} | ng {max(g):.3f} | tex {out[key]['tex']}", flush=True)
json.dump(out, open("research/claude_p5_probes.json", "w"), indent=1)
