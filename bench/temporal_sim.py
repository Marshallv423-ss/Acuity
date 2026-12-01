"""Temporal stabilisation of the sharpening delta (simulation). Per pixel:
   m = |Y_t - Y_{t-1}| / (localRange_t + tau);  w = alpha * saturate(1 - m / m0)
   delta' = lerp(delta_t, delta'_{t-1}, w), then re-limited against the current 3x3 range.
Tests: static scene with DLSS/TAA-like sub-pixel jitter (material flicker), slow and fast pans (ghosting)."""
import math, torch, torch.nn.functional as F
from common import *
from shader_ref import acuity_shader

def luma(x):
    return (x * LUMA).sum(1, keepdim=True)

def range3(Y):
    p = F.pad(Y, (1, 1, 1, 1), mode='replicate')
    return -F.max_pool2d(-p, 3, 1), F.max_pool2d(p, 3, 1)

def run(frames, preset, temporal=None, tau=1e-3):
    outs, hist = [], None
    for x in frames:
        Y = luma(x)
        out = acuity_shader(x, preset=preset)
        delta = luma(out) - Y          # luma delta actually applied (identical for unclipped pixels)
        if temporal is not None:
            alpha, m0 = temporal
            mn, mx = range3(Y)
            if hist is not None:
                Yp, dp = hist
                m = (Y - Yp).abs() / (mx - mn + tau)
                wgt = alpha * (1 - m / m0).clamp(0, 1)
                delta = torch.lerp(delta, dp, wgt)
                delta = torch.max(torch.min(delta, mx - Y), mn - Y)   # stay inside the current local range
            hist = (Y, delta)
        outs.append((x + delta).clamp(0, 1))
    return outs

def shift(src, dx, dy):
    N, C, H, W = src.shape
    th = torch.tensor([[1, 0, 2 * dx / W], [0, 1, 2 * dy / H]], device=DEV, dtype=torch.float32)
    g = F.affine_grid(th.unsqueeze(0).repeat(N, 1, 1), (N, C, H, W), align_corners=False)
    return F.grid_sample(src, g, mode='bicubic', padding_mode='border', align_corners=False).clamp(0, 1)

def sequences():
    src = load_kodak()[1::4]                        # 6 held-out images
    N, C, H, W = src.shape; h, w = H // 2, W // 2
    g = torch.Generator(device='cpu').manual_seed(7)
    seqs = {}
    # static camera, per-frame sub-pixel jitter (+-0.25 output px) + TAA-like softness: material flicker
    gt = q8(resize(src, h, w))
    fr = []
    for t in range(16):
        jx, jy = (torch.rand(2, generator=g) - 0.5).tolist()
        fr.append(q8(gauss_blur(resize(shift(src, jx, jy), h, w), 0.6)))
    seqs['static_jitter'] = (fr, [gt] * 16)
    for name, step in (('slow_pan', (0.25, 0.1)), ('fast_pan', (1.3, 0.6))):
        fr, rf = [], []
        for t in range(16):
            s = shift(src, step[0] * t * 2, step[1] * t * 2)
            rf.append(q8(resize(s, h, w)))
            fr.append(q8(gauss_blur(resize(s, h, w), 0.6)))
        seqs[name] = (fr, rf)
    return seqs

def metrics(outs, refs, ins):
    Lo = [luma(o) for o in outs]; Lr = [luma(r) for r in refs]; Li = [luma(i) for i in ins]
    excess = sum(((Lo[t + 1] - Lo[t]) - (Lr[t + 1] - Lr[t]))[..., 8:-8, 8:-8].abs().mean().item() for t in range(len(Lo) - 1)) / (len(Lo) - 1) * 1000
    lp = sum(lpips_score(q8(o), r) for o, r in zip(outs[2:], refs[2:])) / (len(outs) - 2)   # skip warm-up frames
    tin = sum(((Li[t + 1] - Li[t]) - (Lr[t + 1] - Lr[t]))[..., 8:-8, 8:-8].abs().mean().item() for t in range(len(Li) - 1)) / (len(Li) - 1) * 1000
    return excess, lp, tin

if __name__ == '__main__':
    seqs = sequences()
    with torch.no_grad():
        for preset in (2, 4, 0):
            for temporal in (None, (0.5, 0.25), (0.75, 0.25), (0.75, 0.5), (0.9, 0.25)):
                line = f"preset {preset} temporal {str(temporal):12s}"
                for name, (fr, rf) in seqs.items():
                    outs = run(fr, preset, temporal)
                    ex, lp, tin = metrics(outs, rf, fr)
                    line += f" | {name} flicker {ex:5.2f} (input {tin:4.2f}) LPIPS {lp:.4f}"
                print(line, flush=True)
