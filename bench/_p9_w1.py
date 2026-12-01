"""W1/W2: effect of Fine-pattern protection (Stability) on P9 vs P8, on real XeSS (dev) and grating/noise probes."""
import json, torch, candidate_ref as cr
from candidate_ref import Controls, spatial
from restoration_probes import noise_probes, texture_probes, amplitude, signal_std
from common import q8
from methods import luma

noise = noise_probes(); rows, waves, target, tex_src = texture_probes(); tt = amplitude(target, waves)
cr.ADAPTIVE = 1
out = {}
for band in (None, (1.875, 3.0, 0.2)):
    for stab in (0.0, 0.73, 1.0):
        cr.BAND = band
        fn = lambda x: spatial(x, Controls(stability=stab), False)
        with torch.no_grad():
            ng = max(signal_std(q8(fn(n[None]))[0], luma) / signal_std(n, luma) for k, l, s, n in noise if k == "luma")
            amp = (amplitude(q8(fn(tex_src)), waves) / tt).tolist()
            sharp = (amplitude(q8(fn(target)), waves) / tt).tolist()
        key = f"{'P9' if band else 'P8'} stab{stab}"
        out[key] = {"noise_gain": ng, "blurred_grating": [round(a, 3) for (c, o), a in zip(rows, amp) if o == "horizontal"],
                    "sharp_grating": [round(a, 3) for (c, o), a in zip(rows, sharp) if o == "horizontal"]}
        print(key, out[key], flush=True)
json.dump(out, open("research/claude_p9_w1.json", "w"), indent=1)
