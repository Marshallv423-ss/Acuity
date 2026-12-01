import torch, candidate_ref as cr
from candidate_ref import Controls, spatial
from restoration_probes import noise_probes, texture_probes, amplitude, signal_std
from common import q8
from methods import luma
noise = noise_probes(); rows, waves, target, tex_src = texture_probes()
tt = amplitude(target, waves)
for ad in (False, True):
    cr.ADAPTIVE = ad
    fn = lambda x: spatial(x, Controls(), False)
    g = [signal_std(q8(fn(n[None]))[0], luma) / signal_std(n, luma) for k, l, s, n in noise if k == "luma"]
    amp = (amplitude(q8(fn(tex_src)), waves) / tt).tolist()
    print(f"adaptive {int(ad)} max luma noise gain {max(g):.3f} | texture amp ratios " + " ".join(f"{c}:{a:.2f}" for (c, o), a in zip(rows, amp) if o == "horizontal"))
