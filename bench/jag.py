"""Edge/line jaggedness: AA'd (8x8 coverage) slanted edges and 1px lines at several angles, light TAA-like blur.
Jaggedness = RMS scatter of pixel luma around the binned across-edge profile f(distance) (x1000): the staircase that crawls in motion.
Crispness = 10-90% rise width of the edge profile (px)."""
import math, torch, torch.nn.functional as F
from common import *

def scene(angle, kind, sigma=0.5, N=96):
    yy, xx = torch.meshgrid(torch.arange(N * 8, device=DEV, dtype=torch.float32) / 8, torch.arange(N * 8, device=DEV, dtype=torch.float32) / 8, indexing='ij')
    a = math.radians(angle)
    d = (xx - N / 2) * math.cos(a) + (yy - N / 2) * math.sin(a)
    v = torch.where(d > 0, 0.8, 0.2) if kind == 'edge' else torch.where(d.abs() < 0.5, 0.85, 0.15)
    img = F.avg_pool2d(v.view(1, 1, N * 8, N * 8), 8).repeat(1, 3, 1, 1)
    yy, xx = torch.meshgrid(torch.arange(N, device=DEV, dtype=torch.float32) + 0.5, torch.arange(N, device=DEV, dtype=torch.float32) + 0.5, indexing='ij')
    dist = (xx - N / 2) * math.cos(a) + (yy - N / 2) * math.sin(a)
    return q8(gauss_blur(img, sigma)) if sigma > 0 else q8(img), dist

def measure(fn, angles=(3, 11, 22, 33, 45), kinds=('edge', 'line')):
    jag, wid = [], []
    for kind in kinds:
        for ang in angles:
            x, dist = scene(ang, kind)
            with torch.no_grad():
                y = (fn(x) * LUMA).sum(1)[0]
            m = torch.zeros_like(dist, dtype=torch.bool); m[12:-12, 12:-12] = True
            m &= dist.abs() < 3
            d, v = dist[m], y[m]
            b = torch.round(d * 10)
            res, prof = [], {}
            for u in torch.unique(b):
                s = v[b == u]
                if s.numel() > 2:
                    res.append(((s - s.mean()) ** 2).sum()); prof[u.item() / 10] = s.mean().item()
            jag.append(math.sqrt(sum(r.item() for r in res) / v.numel()) * 1000)
            if kind == 'edge':
                ks = sorted(prof); vals = [prof[k] for k in ks]
                def cross(level):
                    for i in range(len(ks) - 1):
                        if vals[i] <= level < vals[i + 1]:
                            return ks[i] + (level - vals[i]) / (vals[i + 1] - vals[i]) * (ks[i + 1] - ks[i])
                    return float('nan')
                wid.append(cross(0.2 + 0.9 * 0.6) - cross(0.2 + 0.1 * 0.6))
    return sum(jag) / len(jag), sum(wid) / len(wid)

if __name__ == '__main__':
    from shader_ref import acuity_shader
    from methods import cas, nis, rcas
    rows = [('input', lambda x: x)]
    for pid in (0, 2, 4):
        rows += [(f'preset {pid} base', lambda x, p=pid: acuity_shader(x, preset=p)),
                 (f'preset {pid} dir b1 p0', lambda x, p=pid: acuity_shader(x, preset=p, dir_beta=1.0)),
                 (f'preset {pid} dir b1 p8', lambda x, p=pid: acuity_shader(x, preset=p, dir_beta=1.0, dir_p=8)),
                 (f'preset {pid} dir b2 p8', lambda x, p=pid: acuity_shader(x, preset=p, dir_beta=2.0, dir_p=8))]
    rows += [('NIS 0.5', lambda x: nis(x, 0.5)), ('CAS default', lambda x: cas(x, 0.0, 1.0)), ('RCAS 0.2', lambda x: rcas(x, 0.2))]
    for n, f in rows:
        j, w = measure(f)
        print(f"{n:24s} jaggedness {j:6.2f}  edge width {w:.2f}px", flush=True)
