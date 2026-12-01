import candidate_ref as cr
from candidate_ref import Controls, spatial
from restoration_probes import texture_probes, amplitude
from common import q8
rows, waves, target, tex_src = texture_probes(); tt = amplitude(target, waves)
print("input", " ".join(f"{a:.2f}" for (c,o),a in zip(rows,(amplitude(tex_src,waves)/tt).tolist()) if o=="horizontal"))
for stab in (0.73, 0.4, 0.0):
    for ad in (False, True):
        cr.ADAPTIVE = ad
        amp = (amplitude(q8(spatial(tex_src, Controls(stability=stab), False)), waves) / tt).tolist()
        print(f"stab {stab} adaptive {int(ad)}", " ".join(f"{a:.2f}" for (c, o), a in zip(rows, amp) if o == "horizontal"))
