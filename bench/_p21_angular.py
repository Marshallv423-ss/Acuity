"""P21 F1 probe: angular consistency. Sinusoidal Siemens star (96 cycles around, 4x supersampled reference), degraded
by Gaussian blur (sigma 0.8 / 1.2) or bicubic 0.67x down + Lanczos-like bicubic up; 8-bit. Per shader and Strength,
per radial frequency band (0.08-0.30 cycles/px) and angle sector (0, 22.5, 45, 67.5 deg +-6): modulation recovery =
output amplitude / reference amplitude (projection on the star's own cos/sin), and RMSE vs reference in the annulus.
Angular spread = max/min of recovery over the 4 sectors (1 = rotation consistent).
usage: python _p21_angular.py out.json name=shader.fx [...]"""
import json, math, sys
from pathlib import Path
import torch
import torch.nn.functional as F
from acuity_gpu import draw
from candidate_ref import Controls
from common import q8

N = 96; S = 448


def star(scale=4):
    n = S * scale
    y, x = torch.meshgrid(torch.arange(n, dtype=torch.float64) + 0.5, torch.arange(n, dtype=torch.float64) + 0.5, indexing="ij")
    phi = torch.atan2(y - n / 2, x - n / 2)
    img = 0.5 + 0.3 * torch.cos(N * phi)
    return F.avg_pool2d(img[None, None].float(), scale)[0, 0]


def degrade(ref, kind):
    r = ref[None, None]
    if kind.startswith("g"):
        sg = float(kind[1:]); k = int(math.ceil(3 * sg)); ax = torch.arange(-k, k + 1, dtype=torch.float32)
        kk = torch.exp(-ax ** 2 / (2 * sg * sg)); kk /= kk.sum()
        r = F.conv2d(F.pad(r, (k, k, k, k), mode="reflect"), kk.view(1, 1, 1, -1)); r = F.conv2d(r, kk.view(1, 1, -1, 1))
    else:
        r = F.interpolate(F.interpolate(r, scale_factor=0.67, mode="bicubic", antialias=True), size=(S, S), mode="bicubic")
    return r[0, 0].clamp(0, 1)


@torch.inference_mode()
def main(out, *specs):
    shaders = {s.split("=", 1)[0]: Path(s.split("=", 1)[1]).resolve() for s in specs}
    ref = star()
    y, x = torch.meshgrid(torch.arange(S, dtype=torch.float32) + 0.5, torch.arange(S, dtype=torch.float32) + 0.5, indexing="ij")
    rr = ((x - S / 2) ** 2 + (y - S / 2) ** 2).sqrt(); phi = torch.atan2(y - S / 2, x - S / 2)
    fr = N / (2 * math.pi * rr.clamp(min=1e-3))  # local frequency, cycles/px
    cs, sn = torch.cos(N * phi), torch.sin(N * phi)
    ang = torch.rad2deg(phi) % 180
    res = {}
    for kind in ("g0.8", "g1.2", "up0.67"):
        x0 = q8(degrade(ref, kind).expand(3, -1, -1).contiguous()[None].cuda())[0]
        outs = {"input": x0[1].cpu()}
        for name, sh in shaders.items():
            for St in (0.8, 1.6):
                outs[f"{name} S{St}"] = q8(draw(x0, Controls(strength=St), compute=False, shader=sh)[:3].clamp(0, 1)[None])[0, 1].cpu()
        for name, o in outs.items():
            row = {}
            for f0 in (0.08, 0.12, 0.16, 0.20, 0.25, 0.30):
                band = (fr > f0 * 0.93) & (fr < f0 / 0.93)
                rec = []
                for a0 in (0.0, 22.5, 45.0, 67.5):
                    d = torch.minimum((ang - a0).abs(), 180 - (ang - a0).abs()); d2 = torch.minimum((ang - a0 - 90).abs() % 180, 180 - (ang - a0 - 90).abs() % 180)
                    m = band & ((d < 6) | (d2 < 6))
                    amp = lambda im: float(torch.hypot(((im - im[m].mean()) * cs)[m].mean(), ((im - im[m].mean()) * sn)[m].mean()) * 2)
                    rec.append(amp(o) / amp(ref))
                row[f"{f0}"] = {"recovery": rec, "spread": max(rec) / min(rec), "rmse": float(((o - ref)[band] ** 2).mean().sqrt() * 255)}
            res[f"{kind} {name}"] = row
            print(f"{kind:6s} {name:12s} " + " | ".join(f"f{k}: rec {sum(v['recovery'])/4:.3f} spread {v['spread']:.3f} rmse {v['rmse']:.2f}" for k, v in row.items()), flush=True)
    json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:])
