"""H3: angular/frequency response. Gratings cos(2*pi*f*(x cos t + y sin t)) at two contrasts, Gaussian-blurred,
quantized to 8 bit; restored amplitude / true amplitude per angle. -> research/claude_h3_isotropy.json"""
import json, math, torch
from common import q8, gauss_blur
from restoration_probes import grid
from methods import luma
import candidate_ref as cr
from candidate_ref import Controls, spatial
from native_baselines import Setting, batch
size, freqs, angles = 192, (0.08, 0.15, 0.22, 0.30, 0.38), (0, 15, 30, 45, 60, 75, 90)
y, x = grid(size)
def amp(img, wave):
    v = luma(img)[:, 0, 16:-16, 16:-16]; w = wave[16:-16, 16:-16]
    return float(((v - v.mean()) * w).mean() / w.square().mean())
methods = {"HQ": lambda b: spatial(b, Controls(), False), "Fast": lambda b: spatial(b, Controls(), True),
           "Lite": lambda b: spatial(b, Controls(), 2)}
natives = {"RCAS 1.0+dn": Setting("RCAS", (1.0, True)), "AMD CAS 0": Setting("AMD CAS", (0.0,))}
out = {}
for contrast in (0.036, 0.2):
    for sigma in (0.78, 1.2):
        waves = [torch.cos(2 * math.pi * f * (x * math.cos(math.radians(a)) + y * math.sin(math.radians(a))))
                 for f in freqs for a in angles]
        truth = torch.stack([q8(0.48 + contrast * w.expand(3, -1, -1)) for w in waves])
        blurred = q8(gauss_blur(truth, sigma))
        res = {"input": [amp(blurred[i:i + 1], waves[i]) / amp(truth[i:i + 1], waves[i]) for i in range(len(waves))]}
        for name, fn in methods.items():
            o = torch.cat([q8(fn(blurred[i:i + 1].cuda())) for i in range(len(waves))])
            res[name] = [amp(o[i:i + 1], waves[i]) / amp(truth[i:i + 1], waves[i]) for i in range(len(waves))]
        for name, st in natives.items():
            o = q8(batch(st, torch.cat((blurred, torch.ones_like(blurred[:, :1])), 1).cuda())[:, :3]).to(blurred.device)
            res[name] = [amp(o[i:i + 1], waves[i]) / amp(truth[i:i + 1], waves[i]) for i in range(len(waves))]
        key = f"c{contrast}_s{sigma}"
        out[key] = res
        print(f"== contrast {contrast} blur sigma {sigma}: restored/true amplitude; rows f, cols angle {angles}; "
              f"aniso = max/min over angle")
        for name, vals in res.items():
            for fi, f in enumerate(freqs):
                row = vals[fi * len(angles):(fi + 1) * len(angles)]
                print(f"{name:12s} f{f:.2f} " + " ".join(f"{v:5.2f}" for v in row) + f"  aniso {max(row) / max(min(row), 1e-3):5.2f}")
json.dump({"freqs": freqs, "angles": angles, "results": out}, open("research/claude_h3_isotropy.json", "w"), indent=1)
