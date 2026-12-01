import torch
from native_baselines import Setting, batch
from restoration_probes import texture_probes, amplitude
from common import q8
from candidate_ref import Controls, spatial
rows, waves, target, src = texture_probes(); tt = amplitude(target, waves)
print("contrast/orient", [r for r in rows][:12])
def show(name, out):
    amp = (amplitude(q8(out), waves) / tt).tolist()
    print(f"{name:22s}", " ".join(f"{a:.2f}" for (c, o), a in zip(rows, amp) if o == "horizontal"))
show("input", src)
show("Acuity HQ", spatial(src, Controls(), False))
for s in (Setting("RCAS", (0.2, False)), Setting("RCAS", (0.0, False)), Setting("AMD CAS", (0.0,)), Setting("AMD CAS", (1.0,)), Setting("NIS", (0.5,)), Setting("LumaSharpen", (0.65, 0.035, 1, 1.0))):
    show(s.name, batch(s, src))
