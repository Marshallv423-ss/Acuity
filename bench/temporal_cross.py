import torch, torch.nn.functional as F
import temporal_sim as T
from common import *
from shader_ref import acuity_shader
exec(open('temporal_pick.py').read().split("seqs = T.sequences()")[1].split("with torch.no_grad():")[0].replace("seqs['material_flicker']", "MAT"), globals()) if False else None

def run_gate(frames, preset, alpha, m0, gate, tau=1e-3):
    outs, hist = [], None
    for x in frames:
        Y = T.luma(x); out = acuity_shader(x, preset=preset); delta = T.luma(out) - Y
        mn, mx = T.range3(Y)
        if hist is not None:
            Yp, dp = hist
            d = (Y - Yp).abs(); p = F.pad(d, (1, 1, 1, 1), mode='replicate')
            if gate == '3x3':
                dif = F.max_pool2d(p, 3, 1)
            else:
                H, W = d.shape[2:]
                dif = torch.max(torch.max(torch.max(p[..., 1:H+1, 1:W+1], p[..., 0:H, 1:W+1]), torch.max(p[..., 2:H+2, 1:W+1], p[..., 1:H+1, 0:W])), p[..., 1:H+1, 2:W+2])
            wgt = alpha * (1 - (dif / (mx - mn + tau)) / m0).clamp(0, 1)
            delta = torch.lerp(delta, dp, wgt)
            delta = torch.max(torch.min(delta, mx - Y), mn - Y)
        hist = (Y, delta)
        outs.append((x + delta).clamp(0, 1))
    return outs

seqs = T.sequences()
src = load_kodak()[1::4]; h, w = src.shape[2] // 2, src.shape[3] // 2
gt = q8(resize(src, h, w)); base = gauss_blur(gt, 0.6)
tex = (gauss_blur((gt - gauss_blur(gt, 1.0)).abs().mean(1, keepdim=True), 1.5) * 12).clamp(0, 1)
g = torch.Generator(device=DEV).manual_seed(11)
fr = []
for t in range(16):
    n = torch.randn(base.shape, generator=g, device=DEV); fr.append(q8(base + (n - gauss_blur(n, 1.2)) * 0.03 * tex))
seqs['material_flicker'] = (fr, [gt] * 16)
with torch.no_grad():
    for preset in (0, 2):
        for gate in ('3x3', 'cross'):
            line = f"preset {preset} gate {gate:5s}"
            for name in ('material_flicker', 'static_jitter', 'slow_pan', 'fast_pan'):
                frs, rf = seqs[name]
                ex, lp, tin = T.metrics(run_gate(frs, preset, 0.75, 0.35, gate), rf, frs)
                line += f" | {name[:8]} {ex:5.2f}/{lp:.4f}"
            print(line, flush=True)
