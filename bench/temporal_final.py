"""Final temporal-stabilisation numbers using the exact shader mirror (3-pass technique)."""
import torch
import temporal_sim as T
from common import *
from shader_ref import acuity_temporal_sequence

seqs = T.sequences()
src = load_kodak()[1::4]; h, w = src.shape[2] // 2, src.shape[3] // 2
gt = q8(resize(src, h, w)); base = gauss_blur(gt, 0.6)
tex = (gauss_blur((gt - gauss_blur(gt, 1.0)).abs().mean(1, keepdim=True), 1.5) * 12).clamp(0, 1)
g = torch.Generator(device=DEV).manual_seed(11)
fr = []
for t in range(16):
    n = torch.randn(base.shape, generator=g, device=DEV); fr.append(q8(base + (n - gauss_blur(n, 1.2)) * 0.03 * tex))
seqs['material_flicker'] = (fr, [gt] * 16)
order = ('material_flicker', 'static_jitter', 'slow_pan', 'fast_pan')
with torch.no_grad():
    print('input (no sharpening): ' + ' | '.join(f"{k} flicker {T.metrics(seqs[k][0], seqs[k][1], seqs[k][0])[0]:5.2f} LPIPS {T.metrics(seqs[k][0], seqs[k][1], seqs[k][0])[1]:.4f}" for k in order))
    for preset in (0, 2, 4, 1, 3, 5):
        for tmp in (0.0, 0.75):
            line = f"preset {preset} temporal {tmp:4.2f}"
            for k in order:
                ex, lp, _ = T.metrics(acuity_temporal_sequence(seqs[k][0], tmp, preset=preset), seqs[k][1], seqs[k][0])
                line += f" | {k[:8]} {ex:5.2f}/{lp:.4f}"
            print(line, flush=True)
