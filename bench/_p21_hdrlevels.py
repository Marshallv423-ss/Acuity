"""P21 H11 probe: HDR shadows, mid-tones, highlights and emissives. Gray scenes 512x384: 6 horizontal bands, each a run
of 32 px stripes between luminance lo and 4 x lo (nits; band lo = 0.05, 0.5, 5, 50, 500, 2000), plus a smooth ramp row
with 1-code PQ noise; sharp reference blurred (Gaussian 0.8) in linear light. Encoded per space (1 SDR: nits / 100,
sRGB-like 2.2 gamma, bands <= 100 nits; 2 scRGB: nits / 80; 3 HDR10 PQ; 4 HLG: nits / 1000, bands <= 1000 nits). Real P21,
pixel path, S 1.6. Per band, in PQ code units (10-bit 1023 scale) of the decoded output: restoration (RMSE vs ref,
input -> output), overshoot and undershoot past the step as % of the step, non-finite / negative counts.
usage: python _p21_hdrlevels.py out.json shader.fx"""
import json, sys
import numpy as np, torch
from pathlib import Path
from acuity_gpu import draw
from candidate_ref import Controls, encode_hdr, decode_hdr
from _p21_dof import gblur

W, BH = 512, 64
LEVELS = (0.05, 0.5, 5.0, 50.0, 500.0, 2000.0)
PQ = lambda nits: encode_hdr((nits / 10000).clamp(0, 1), 3) * 1023


def enc(nits, sp):
    if sp == 1: return (nits / 100).clamp(0, 1) ** (1 / 2.2)
    if sp == 2: return nits / 80
    if sp == 3: return encode_hdr((nits / 10000).clamp(0, 1), 3)
    return encode_hdr((nits / 1000).clamp(0, 1), 4)


def dec(x, sp):
    if sp == 1: return x.clamp(0, 1) ** 2.2 * 100
    if sp == 2: return x * 80
    if sp == 3: return decode_hdr(x, 3) * 10000
    return decode_hdr(x, 4) * 1000


def main(out, shader, S=1.6):
    res = {}
    xs = torch.arange(W, device="cuda")
    stripe = ((xs // 32) % 2).float()
    for sp in (1, 2, 3, 4):
        cap = {1: 100, 4: 1000}.get(sp, 1e9)
        bands = [lo for lo in LEVELS if 4 * lo <= cap]
        ref = torch.cat([(lo * (1 + 3 * stripe)).view(1, W).repeat(BH, 1) for lo in bands], 0)[None, None].repeat(1, 3, 1, 1)
        x = enc(gblur(ref, 0.8), sp); r = ref
        y = draw(x[0], Controls(strength=S), compute=False, space=sp, shader=Path(shader).resolve())[:3][None]
        bad = int((~torch.isfinite(y)).sum()); neg = int((y < 0).sum())
        yo, yi, yr = PQ(dec(y, sp)[:, 1]), PQ(dec(x, sp)[:, 1]), PQ(r[:, 1])
        for i, lo in enumerate(bands):
            sl = slice(i * BH + 8, (i + 1) * BH - 8)
            o, a, t = yo[0, sl], yi[0, sl], yr[0, sl]
            step = float(PQ(torch.tensor(4 * lo)) - PQ(torch.tensor(lo)))
            hi_t, lo_t = float(t.max()), float(t.min())
            rec = {"rmse_in": float((a - t).square().mean().sqrt()), "rmse_out": float((o - t).square().mean().sqrt()),
                   "over_pct": 100 * max(float(o.max()) - hi_t, 0) / step, "under_pct": 100 * max(lo_t - float(o.min()), 0) / step, "step_pq": step}
            res[f"sp{sp} {lo:g}"] = rec
            print(f"space {sp} band {lo:7g} nits step {step:6.1f} PQ: rmse {rec['rmse_in']:6.2f} -> {rec['rmse_out']:6.2f}  over {rec['over_pct']:5.1f}%  under {rec['under_pct']:5.1f}%", flush=True)
        print(f"space {sp}: non-finite {bad}, negative {neg}")
        res[f"sp{sp} bad"] = {"nonfinite": bad, "negative": neg}
    Path(out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
