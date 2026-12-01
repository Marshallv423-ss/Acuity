import torch, torch.nn.functional as F
import temporal_sim as T
from common import *
from shader_ref import acuity_shader

def bilinear(img, dx, dy):
    """Sample img (1-channel, N,1,H,W) at p + (dx,dy) per pixel, clamp addressing (like a linear CLAMP sampler)."""
    N, C, H, W = img.shape
    ys, xs = torch.meshgrid(torch.arange(H, device=DEV, dtype=torch.float32), torch.arange(W, device=DEV, dtype=torch.float32), indexing='ij')
    gx = ((xs + dx[:, 0] + 0.5) / W) * 2 - 1
    gy = ((ys + dy[:, 0] + 0.5) / H) * 2 - 1
    return F.grid_sample(img, torch.stack([gx, gy], -1), mode='bilinear', padding_mode='border', align_corners=False)

def run_mc(frames, preset, alpha, m0, maxv=1.5, tau=1e-3, nb=False):
    outs, hist = [], None
    for x in frames:
        Y = T.luma(x); out = acuity_shader(x, preset=preset); delta = T.luma(out) - Y
        mn, mx = T.range3(Y)
        if hist is not None:
            Yp, dp = hist
            p = F.pad(Y, (1, 1, 1, 1), mode='replicate')
            Lx = 0.5 * (p[..., 1:-1, 2:] - p[..., 1:-1, :-2]); Ly = 0.5 * (p[..., 2:, 1:-1] - p[..., :-2, 1:-1])
            dY = Y - Yp
            g2 = Lx * Lx + Ly * Ly + 1e-6
            vx = (dY * Lx / g2).clamp(-maxv, maxv); vy = (dY * Ly / g2).clamp(-maxv, maxv)   # content came from p - v ... sample prev at p + dY*grad/|grad|^2
            Yh = bilinear(Yp, vx, vy); dh = bilinear(dp, vx, vy)
            r = (Y - Yh).abs()
            if nb:
                r = F.max_pool2d(F.pad(r, (1, 1, 1, 1), mode='replicate'), 3, 1)
            wgt = alpha * (1 - (r / (mx - mn + tau)) / m0).clamp(0, 1)
            delta = torch.lerp(delta, dh, wgt)
            delta = torch.max(torch.min(delta, mx - Y), mn - Y)
        hist = (Y, delta)
        outs.append((x + delta).clamp(0, 1))
    return outs

if __name__ == '__main__':
    seqs = T.sequences()
    with torch.no_grad():
        for preset in (0, 2):
            for cfg in (None, (0.75, 0.5, 1.5, 1e-3, False), (0.75, 0.25, 1.5, 1e-3, False), (0.75, 0.5, 1.5, 1e-3, True), (0.9, 0.5, 1.5, 1e-3, True)):
                line = f"preset {preset} {str(cfg and (cfg[0], cfg[1], 'nb' if cfg[4] else 'px')):18s}"
                for name, (fr, rf) in seqs.items():
                    outs = T.run(fr, preset, None) if cfg is None else run_mc(fr, preset, *cfg)
                    ex, lp, tin = T.metrics(outs, rf, fr)
                    line += f" | {name} flick {ex:5.2f} LPIPS {lp:.4f}"
                print(line, flush=True)
