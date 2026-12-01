"""P11 in-game before/after pairs (ReShade SaveBeforeShot) from Dawnwalker; measures what Acuity did.

Same spectral gains as _p9_pareto.py (g_mid 0.10-0.30 c/px, g_hf 0.40-0.50) on BT.709 luma of the PNG codes.
Top 16 rows (driver/DLSS debug text) are cropped. Frames with mean luma < 0.02 are skipped (black/loading).
"""
import glob, json, re, sys
from pathlib import Path
import numpy as np, torch
from PIL import Image
from _p9_pareto import spec_power

D = Path(__file__).parent / "research" / "ingame" / "p11"
GROUPS = [(range(1, 5), "Preset 4 (Upscaled 50-58%: S1.45, P0.73)"), (range(5, 8), "Custom S0.80"),
          (range(8, 11), "Custom S1.63"), (range(11, 14), "Custom S4.00")]


def luma(p):
    a = np.asarray(Image.open(p).convert("RGB"), dtype=np.float32)[16:] / 255.0
    return torch.from_numpy(a @ np.array([0.2126, 0.7152, 0.0722], np.float32)).cuda()


def maxmin3(y):
    p = torch.nn.functional.pad(y[None, None], (1, 1, 1, 1), mode="replicate")
    u = p.unfold(2, 3, 1).unfold(3, 3, 1).reshape(*y.shape, 9)
    return u.max(-1).values, u.min(-1).values


rows = []
for a in sorted(glob.glob(str(D / "* After.png"))):
    n = int(re.search(r"_(\d+) After", a).group(1))
    x, y = luma(a.replace(" After", " Before")), luma(a)
    if float(x.mean()) < 0.02:
        continue
    hi, lo = maxmin3(x)
    over = torch.clamp(y - hi, min=0) + torch.clamp(lo - y, min=0)
    d = (y - x).abs()
    r = {"pair": n, "group": next(g for rg, g in GROUPS if n in rg), "mean_luma": float(x.mean()),
         "g_mid": float((spec_power(y, 0.10, 0.30) / spec_power(x, 0.10, 0.30)).sqrt()),
         "g_hf": float((spec_power(y, 0.40, 0.50) / spec_power(x, 0.40, 0.50)).sqrt()),
         "change_rms_x1000": float(1000 * (y - x).square().mean().sqrt()),
         "changed_px_frac_ge2_codes": float((d >= 2 / 255).float().mean()),
         "p99_abs_change_codes": float(torch.quantile(d.flatten()[::7], 0.99) * 255),
         "overshoot_rms_x1000": float(1000 * over.square().mean().sqrt()),
         "overshoot_px_frac_ge2_codes": float((over >= 2 / 255).float().mean())}
    rows.append(r)
    print(f"{n:2d} {r['group'][:14]:14s} L {r['mean_luma']:.3f} gmid {r['g_mid']:.3f} ghf {r['g_hf']:.3f} chg {r['change_rms_x1000']:.1f} "
          f"px>=2 {r['changed_px_frac_ge2_codes']:.3f} p99 {r['p99_abs_change_codes']:.1f} os {r['overshoot_rms_x1000']:.2f} os>=2 {r['overshoot_px_frac_ge2_codes']:.4f}")
summ = {}
for _, g in GROUPS:
    rr = [r for r in rows if r["group"] == g]
    summ[g] = {k: float(np.mean([r[k] for r in rr])) for k in rr[0] if k not in ("pair", "group")} | {"pairs": len(rr)}
    print(g, {k: round(v, 3) for k, v in summ[g].items()})
out = Path(__file__).parent / "research" / "claude_p11_ingame.json"
out.write_text(json.dumps({"note": __doc__, "game": "The Blood of Dawnwalker, D3D12, DLSS, swap chain 1280x720 R10G10B10A2, ReShade 6.8.0, Acuity P11 HQ ADAPTIVE=1 TEMPORAL=1",
                           "rows": rows, "summary": summ}, indent=1))
