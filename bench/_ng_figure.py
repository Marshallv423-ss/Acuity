"""NG figure: normalised radial response of band kernels vs the real-render target, and mean input/reference coherence.
-> research/figures/ng_frequency_response.png"""
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from _ng_kernels import response, spectra_target, p15_band, dog

ng1 = np.array(json.load(open("research/claude_ng_candidate_ng1.json"))["kernel"])
fit7 = np.array(json.load(open("research/claude_ng_kernels.json"))["fit energy 7x7"]["kernel"])
series = [("P15 band", p15_band(), "#257de0", "-"), ("NG1 (learned 5x5)", ng1, "#f47230", "-"),
          ("DoG 0.6/1.2", dog(0.6, 1.2), "#00b894", "--"), ("Target fit 7x7", fit7, "#f2a600", "-.")]
sp = json.load(open("research/claude_ng_spectra.json")); e = np.array(sp["edges"]); fc = 0.5 * (e[1:] + e[:-1])
fams = [k for k in sp["families"] if not k.startswith("bsds")]
coh = np.mean([sp["families"][k]["coh"] for k in fams], 0)
T = spectra_target("energy"); tf = np.linspace(0, 0.5, 101); tv = T(tf); tv = tv / tv.max()
plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#9c9c9c", "axes.labelcolor": "#333333", "xtick.color": "#555555", "ytick.color": "#555555"})
fig, (a, b) = plt.subplots(1, 2, figsize=(10, 3.8), dpi=150)
a.plot(tf, tv, color="#6b6b6b", lw=2, ls=":", label="Real-render target (ref/input energy - 1)")
a.text(0.5, tv[-1] - 0.05, "  target", color="#333333", va="center", fontsize=8)
for name, K, col, ls in series:
    r = response(K); rad = np.array(r["radial"]) / r["peak"]
    a.plot(r["fc"], rad, color=col, lw=2, ls=ls, label=name)
    a.text(r["fc"][-1] + 0.005, rad[-1], name.split(" (")[0], color="#333333", va="center", fontsize=8)
a.set_xlim(0, 0.6); a.set_ylim(0, 1.08); a.set_xlabel("radial frequency (cycles/px)"); a.set_ylabel("response / peak")
a.set_title("Band-kernel radial response (normalised)", fontsize=10, loc="left"); a.grid(alpha=0.25, lw=0.6)
a.legend(frameon=False, fontsize=7.5, loc="lower center")
b.plot(fc, coh, color="#257de0", lw=2)
b.set_xlim(0, 0.5); b.set_ylim(0, 1.02); b.set_xlabel("radial frequency (cycles/px)"); b.set_ylabel("coherence")
b.set_title("Input/reference coherence, real-render dev mean", fontsize=10, loc="left"); b.grid(alpha=0.25, lw=0.6)
for s in (a, b):
    for k in ("top", "right"): s.spines[k].set_visible(False)
fig.tight_layout(); fig.savefig("research/figures/ng_frequency_response.png"); print("ok")
