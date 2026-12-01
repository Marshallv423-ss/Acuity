import sys, numpy as np, torch
from PIL import Image
from native_baselines import Setting, batch
import candidate_ref as cr
src = sys.argv[1]
x = torch.from_numpy(np.asarray(Image.open(f"research/ingame/{src}.png").convert("RGB")).astype(np.float32) / 255).permute(2, 0, 1)[None]
x = torch.cat((x, torch.ones_like(x[:, :1])), 1)
m, nf = cr.scale_map(x[:, :3].cuda(), 1)
m = torch.as_tensor(m); print("m map: mean %.2f p10 %.2f p50 %.2f p90 %.2f" % (m.mean(), m.quantile(.1), m.median(), m.quantile(.9)))
print("noise floor (8-bit) median %.2f" % (255 * torch.as_tensor(nf).median()))
for name, args in (("user adaptive", (3.0, 0.73, 0.0, 0.015)), ("user fixed", (3.0, 0.73, 0.0, 0.015)), ("default 0.8", (0.8, 0.73, 0.0, 0.0))):
    meth = "Acuity HQ fixed" if "fixed" in name else "Acuity HQ"
    y = batch(Setting(meth, args), x)[:, :3].cpu()
    d = (y - x[:, :3]).abs().mean(1)[0] * 255
    print(f"{name:14s} mean|d| {d.mean():.3f} p90 {d.quantile(.9) if d.numel() < 1.6e7 else 0:.2f} p99 {np.percentile(d.numpy(), 99):.2f} frac>2 {(d > 2).float().mean():.4f}")
    Image.fromarray((y[0].permute(1, 2, 0).clamp(0, 1).numpy() * 255 + .5).astype(np.uint8)).save(f"research/ingame/{src}_{name.replace(' ', '_')}.png")
