"""Quality-vs-cost frontier: BSDS test composite (claude_test_p5_summary.json) vs 4K time (claude_timing.json).
Usage: python make_frontier.py -> research/figures_p5/frontier.png"""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

S = json.load(open("research/claude_test_p5_summary.json"))
T = json.load(open("research/claude_timing.json"))["3840x2160"]
A = "0.8/0.73/0.0/0.0"
PTS = [  # label, summary key, timing key, group
    ("HQ", f"Acuity HQ {A}", "Acuity HQ", 0), ("Fast", f"Acuity Fast {A}", "Acuity Fast", 0), ("Lite", f"Acuity Lite {A}", "Acuity Lite", 0),
    ("HQ fixed", f"Acuity HQ fixed {A}", "Acuity HQ fixed", 1), ("Fast fixed", f"Acuity Fast fixed {A}", "Acuity Fast fixed", 1),
    ("Lite fixed", f"Acuity Lite fixed {A}", "Acuity Lite fixed", 1),
    ("RCAS 0.2", "RCAS 0.2/False", "RCAS 0.2/False", 2), ("RCAS 1.0 + denoise", "RCAS 1.0/True", "RCAS 1.0/True", 2),
    ("AMD CAS", "AMD CAS 0.0", "AMD CAS 0.0", 2), ("ReShade CAS", "ReShade CAS 0.0/1.0", "ReShade CAS 0.0/1.0", 2),
    ("NIS 0.5", "NIS 0.5", "NIS 0.5", 2), ("LumaSharpen", "LumaSharpen 0.65/0.035/1/1.0", "LumaSharpen 0.65/0.035/1/1.0", 2)]
COL = ("#2a78d6", "#1baf7a", "#eb6834")
NAME = ("Acuity, adaptive (P5 default)", "Acuity, fixed strength", "Competitors")
fig, ax = plt.subplots(figsize=(8, 5.2), dpi=150)
fig.patch.set_facecolor("#fcfcfb"); ax.set_facecolor("#fcfcfb")
for g in range(3):
    xs = [T[t] for _, _, t, gg in PTS if gg == g]; ys = [S[s]["composite"] for _, s, _, gg in PTS if gg == g]
    ax.scatter(xs, ys, s=64, color=COL[g], edgecolor="#fcfcfb", linewidth=2, label=NAME[g], zorder=3)
    if g < 2:
        order = sorted(zip(xs, ys)); ax.plot(*zip(*order), color=COL[g], linewidth=2, alpha=0.6, zorder=2)
inp = S["Input"]["composite"]
ax.axhline(inp, color="#52514e", linewidth=1, linestyle="--"); ax.text(0.205, inp + 0.006, "unfiltered input", color="#52514e", fontsize=8)
for lab, s, t, g in PTS:
    ax.annotate(lab, (T[t], S[s]["composite"]), xytext=(6, -3 if g else 4), textcoords="offset points", fontsize=8, color="#0b0b0b")
ax.set_xlabel("GPU time at 3840×2160, ms (RTX 5070, D3D11)", color="#52514e")
ax.set_ylabel("BSDS test composite loss (lower is better)", color="#52514e")
ax.set_title("Restoration quality vs GPU cost (held-out BSDS500 test, 48 × 23)", color="#0b0b0b", fontsize=11, loc="left")
ax.grid(color="#e6e5e0", linewidth=0.8); ax.set_axisbelow(True)
for sp in ("top", "right"): ax.spines[sp].set_visible(False)
for sp in ("left", "bottom"): ax.spines[sp].set_color("#c3c2b7")
ax.tick_params(colors="#52514e"); ax.legend(frameon=False, fontsize=8, loc="upper right")
fig.tight_layout(); fig.savefig("research/figures_p5/frontier.png"); print("ok")
