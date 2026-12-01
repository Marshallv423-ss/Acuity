import json, torch, candidate_ref as cr
from restoration_probes import noise_probes, texture_probes, amplitude, signal_std
from exp_spatial import edge_stats
from common import q8
from methods import luma
import p9_proto as pp
cr.ADAPTIVE = 1; cr.BAND = None
noise = noise_probes(); rows, waves, target, tex_src = texture_probes(); tt = amplitude(target, waves)
out = {}
for st in (0.0, 0.73, 1.0):
    for name, fn in (("P9", lambda x: pp.p9(x, 0.8, nfm=3, stability=st)), ("H19", lambda x: pp.p9(x, 0.8, 4.0, nfm=3, rho=1.0, stability=st))):
        with torch.no_grad():
            ng = max(signal_std(q8(fn(n[None]))[0], luma) / signal_std(n, luma) for k, l, s, n in noise if k == "luma")
            bl = (amplitude(q8(fn(tex_src)), waves) / tt).tolist(); sh = (amplitude(q8(fn(target)), waves) / tt).tolist()
            e = edge_stats(fn) if st == 0.73 else {}
        key = f"{name} stab{st}"
        out[key] = {**e, "noise_gain": ng, "blurred": [round(a, 3) for (c, o), a in zip(rows, bl) if o == "horizontal"], "sharp": [round(a, 3) for (c, o), a in zip(rows, sh) if o == "horizontal"]}
        print(key, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in out[key].items()}, flush=True)
json.dump(out, open("research/claude_p9_h19_probes.json", "w"), indent=1)
