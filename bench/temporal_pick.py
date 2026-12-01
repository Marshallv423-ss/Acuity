import torch, torch.nn.functional as F
import temporal_sim as T
from common import *
from shader_ref import acuity_shader

def run_nb(frames, preset, alpha, m0, tau=1e-3):
    outs, hist = [], None
    for x in frames:
        Y = T.luma(x); out = acuity_shader(x, preset=preset); delta = T.luma(out) - Y
        if alpha > 0:
            mn, mx = T.range3(Y)
            if hist is not None:
                Yp, dp = hist
                dif = F.max_pool2d(F.pad((Y - Yp).abs(), (1, 1, 1, 1), mode='replicate'), 3, 1)
                wgt = alpha * (1 - (dif / (mx - mn + tau)) / m0).clamp(0, 1)
                delta = torch.lerp(delta, dp, wgt)
                delta = torch.max(torch.min(delta, mx - Y), mn - Y)
            hist = (Y, delta)
        outs.append((x + delta).clamp(0, 1))
    return outs

seqs = T.sequences()
# material flicker: static geometry, per-frame texture-correlated fluctuations (TAA/DLSS residual on detailed materials)
src = load_kodak()[1::4]; h, w = src.shape[2] // 2, src.shape[3] // 2
gt = q8(resize(src, h, w)); base = gauss_blur(gt, 0.6)
tex = (gauss_blur((gt - gauss_blur(gt, 1.0)).abs().mean(1, keepdim=True), 1.5) * 12).clamp(0, 1)
g = torch.Generator(device=DEV).manual_seed(11)
fr = []
for t in range(16):
    n = torch.randn(base.shape, generator=g, device=DEV)
    n = (n - gauss_blur(n, 1.2)) * 0.03 * tex
    fr.append(q8(base + n))
seqs['material_flicker'] = (fr, [gt] * 16)
with torch.no_grad():
    for preset in (0, 2, 4):
        for alpha, m0 in ((0, 0), (0.5, 0.35), (0.75, 0.25), (0.75, 0.35), (0.75, 0.5), (0.85, 0.35)):
            line = f"preset {preset} a={alpha} m0={m0}"
            for name in ('material_flicker', 'static_jitter', 'slow_pan', 'fast_pan'):
                frs, rf = seqs[name]
                ex, lp, tin = T.metrics(run_nb(frs, preset, alpha, m0), rf, frs)
                line += f" | {name[:8]} {ex:5.2f}/{lp:.4f}"
            print(line, flush=True)
