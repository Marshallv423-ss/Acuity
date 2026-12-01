"""H12: blurred grating vs a sharp grating of the blurred amplitude: are they distinguishable? P7 (no gate) vs P8 restoration on both.
-> research/claude_h12_grating.json"""
import json, torch, candidate_ref as cr
from candidate_ref import Controls, spatial
from restoration_probes import texture_probes, amplitude
from common import q8
rows, waves, target, blurred = texture_probes()
true_amp = amplitude(target, waves)
blur_amp = amplitude(blurred, waves)
# Sharp grating with the blurred amplitude (same mean 0.48), quantized like the probe.
sharp_low = q8(0.48 + (blur_amp / (amplitude(0.48 + waves[:, None].expand(-1, 3, -1, -1), waves)))[:, None, None, None] * waves[:, None].expand(-1, 3, -1, -1))
out = {}
for name, pr in (("P7", None), ("P8", (0.5, 0.5))):
    cr.PEAK_REGIONAL = pr
    fn = lambda x: spatial(x, Controls(), False)
    a_b = (amplitude(q8(fn(blurred)), waves) / true_amp).tolist()
    a_s = (amplitude(q8(fn(sharp_low)), waves) / amplitude(sharp_low, waves)).tolist()
    out[name] = {}
    for (c, o), x, y in zip(rows, a_b, a_s):
        if o == "horizontal":
            out[name][str(c)] = {"blurred_vs_truth": round(x, 3), "sharp_lowcontrast_vs_itself": round(y, 3)}
diff = (blurred - sharp_low).abs().flatten(1).amax(1)
out["max_input_difference_code_values"] = {str(c): round(255 * float(d), 2) for (c, o), d in zip(rows, diff) if o == "horizontal"}
print(json.dumps(out, indent=1)); json.dump(out, open("research/claude_h12_grating.json", "w"), indent=1)
