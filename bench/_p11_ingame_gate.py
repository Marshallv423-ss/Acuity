"""How the P11 softness gate splits real Dawnwalker (DLSS) frames: band share vs pixel (P8) share, and spectra."""
import glob, re, json
from pathlib import Path
import numpy as np, torch
from PIL import Image
import candidate_ref as cr
from _p9_pareto import spec_power
D = Path(__file__).parent / "research" / "ingame" / "p11"
def load(p): return torch.from_numpy(np.asarray(Image.open(p).convert("RGB"), np.float32) / 255).permute(2, 0, 1)[None].cuda()
rows = []
for b in sorted(glob.glob(str(D / "* Before.png")), key=lambda f: int(re.search(r"_(\d+) Before", f).group(1))):
    n = int(re.search(r"_(\d+) Before", b).group(1)); x = load(b)
    if float(x.mean()) < 0.02: continue
    m, quiet = cr.regional(x, 1); w = ((m - 0.5) / 0.5).clamp(0, 1)[..., 16:, :]
    y = cr.perceptual_luma(x, 1)[0, 0, 16:]
    p = [float(spec_power(y, lo, hi)) for lo, hi in ((0.05, 0.10), (0.10, 0.30), (0.30, 0.40), (0.40, 0.50))]
    r = {"pair": n, "w_mean": float(w.mean()), "frac_soft_w1": float((w >= 1).float().mean()), "frac_sharp_w0": float((w <= 0).float().mean()),
         "m_median": float(m[..., 16:, :].median()), "hf_over_mid_amp": (p[3] / p[1]) ** 0.5}
    rows.append(r); print(r)
print("mean w", np.mean([r["w_mean"] for r in rows]))
(Path(__file__).parent / "research" / "claude_p11_ingame_gate.json").write_text(json.dumps(rows, indent=1))
