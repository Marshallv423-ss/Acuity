"""P21 S1 probe: thin structures vs impulses and grain (pixel path, real shaders through gpurun).
Scene (256x256, luma-grey RGB): 1 px and 2 px bright and dark lines at 0 / 22.5 / 45 / 67.5 / 90 deg on 0.45 grey,
Gaussian blur sigma 0.7 or 1.0, then additive Gaussian grain (0 / 1.5 / 4 codes) and isolated single-pixel impulses
(+-24 codes, 1 per 200 px, not in the reference), 8-bit quantised. Reference: the sharp, clean lines.
Per shader and Strength: line RMSE vs reference on line pixels (and their 1 px neighbourhood), line peak recovery
(mean |out - grey| / |ref - grey| on line-centre pixels), flat grain gain (output std / input std away from lines and
impulses), impulse gain (output |deviation| / input at impulse pixels).
usage: python _p21_thin.py out.json name=shader.fx [name=shader.fx ...]"""
import json, math, sys
from pathlib import Path
import torch
import torch.nn.functional as F
from acuity_gpu import draw
from candidate_ref import Controls
from common import q8

DEV = "cuda"
G = 0.45


def scene(sigma, grain, seed):
    gen = torch.Generator(device="cpu").manual_seed(seed)
    S = 256; y, x = torch.meshgrid(torch.arange(S, dtype=torch.float32) + 0.5, torch.arange(S, dtype=torch.float32) + 0.5, indexing="ij")
    ref = torch.full((S, S), G); centre = torch.zeros(S, S, dtype=torch.bool); near = torch.zeros(S, S, dtype=torch.bool)
    k = 0
    for ang in (0.0, 22.5, 45.0, 67.5, 90.0):
        for width, sign in ((1.0, 1), (1.0, -1), (2.0, 1), (2.0, -1)):
            t = math.radians(ang); off = 12 + 12.4 * k; k += 1
            d = (x - S / 2) * math.sin(t) - (y - S / 2) * math.cos(t) - (off - S / 2)
            cover = (0.5 * width + 0.5 - d.abs()).clamp(0, 1)  # box-filtered line of the given width
            ref = ref + sign * 0.3 * cover
            centre |= d.abs() < 0.5 * width; near |= d.abs() < 0.5 * width + 1.5
    ref = ref.clamp(0, 1)
    r = int(math.ceil(3 * sigma)); ax = torch.arange(-r, r + 1, dtype=torch.float32); kk = torch.exp(-ax ** 2 / (2 * sigma ** 2)); kk /= kk.sum()
    b = F.conv2d(F.pad(ref[None, None], (r, r, r, r), mode="replicate"), kk.view(1, 1, 1, -1))
    b = F.conv2d(b, kk.view(1, 1, -1, 1))[0, 0]
    noise = torch.randn(S, S, generator=gen) * grain / 255
    imp = (torch.rand(S, S, generator=gen) < 1 / 200) & ~near
    imp &= ~F.max_pool2d(F.pad(imp[None, None].float(), (1, 1, 1, 1)), 3, 1)[0, 0].bool() | imp  # keep
    sgn = torch.where(torch.rand(S, S, generator=gen) < 0.5, -1.0, 1.0)
    inp = (b + noise + imp.float() * sgn * 24 / 255).clamp(0, 1)
    return inp, ref, centre, near, imp


@torch.inference_mode()
def main(out, *specs):
    shaders = {s.split("=", 1)[0]: Path(s.split("=", 1)[1]).resolve() for s in specs}
    res = {}
    for sigma in (0.7, 1.0):
        for grain in (0.0, 1.5, 4.0):
            inp, ref, centre, near, imp = scene(sigma, grain, seed=int(sigma * 10) * 7 + int(grain * 2))
            x = q8(inp.expand(3, -1, -1).contiguous()[None].to(DEV))[0]
            iy = x[1].cpu(); ref = ref; flat = ~near & ~F.max_pool2d(imp[None, None].float(), 5, 1, 2)[0, 0].bool()
            for name, sh in shaders.items():
                for S in (0.8, 1.6, 2.4):
                    y = q8(draw(x, Controls(strength=S), compute=False, shader=sh)[:3].clamp(0, 1)[None])[0, 1].cpu()
                    row = {"line_rmse": float(((y - ref)[near] ** 2).mean().sqrt() * 255),
                           "in_rmse": float(((iy - ref)[near] ** 2).mean().sqrt() * 255),
                           "peak": float((y - G).abs()[centre].mean() / (ref - G).abs()[centre].mean()),
                           "grain_gain": float((y[flat] - y[flat].mean()).std() / max(float((iy[flat] - iy[flat].mean()).std()), 1e-6)) if grain else None,
                           "impulse_gain": float((y - G)[imp].abs().mean() / (iy - G)[imp].abs().mean())}
                    res[f"s{sigma} g{grain} {name} S{S}"] = row
                    print(f"sigma {sigma} grain {grain:3.1f} {name:10s} S{S}: line rmse {row['line_rmse']:6.2f} (in {row['in_rmse']:.2f}) peak {row['peak']:.3f}"
                          f" grain x{row['grain_gain'] or 0:.3f} impulse x{row['impulse_gain']:.3f}", flush=True)
    json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:])
