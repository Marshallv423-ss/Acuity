"""Shared benchmark infrastructure: data, degradations, metrics. All tensors are (N,3,H,W) float32 sRGB-encoded in [0,1] on CUDA."""
import glob, os, math
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

DEV = 'cuda'
ROOT = os.path.dirname(os.path.abspath(__file__))
LUMA = torch.tensor([0.2126, 0.7152, 0.0722], device=DEV).view(1, 3, 1, 1)


def load_kodak():
    imgs = []
    for p in sorted(glob.glob(os.path.join(ROOT, 'ext', 'kodak', '*.png'))):
        a = np.asarray(Image.open(p).convert('RGB'), dtype=np.float32) / 255.0
        if a.shape[0] > a.shape[1]:
            a = np.ascontiguousarray(np.rot90(a))
        imgs.append(a)
    return torch.from_numpy(np.stack(imgs)).permute(0, 3, 1, 2).to(DEV)


def load_urban(n=24):
    imgs = []
    files = sorted(glob.glob(os.path.join(ROOT, 'ext', 'urban100', 'Urban100_HR', '*.png')))[::max(1, 100 // n)][:n]
    for p in files:
        a = np.asarray(Image.open(p).convert('RGB'), dtype=np.float32) / 255.0
        if a.shape[0] > a.shape[1]:
            a = np.ascontiguousarray(np.rot90(a))
        h, w = a.shape[:2]
        y0, x0 = (h - 512) // 2, (w - 768) // 2
        imgs.append(a[y0:y0 + 512, x0:x0 + 768])
    return torch.from_numpy(np.stack(imgs)).permute(0, 3, 1, 2).to(DEV)


def load_src(src):
    return load_urban() if src == 'urban' else load_kodak()


def resize(x, h, w, mode='bicubic'):
    aa = mode in ('bicubic', 'bilinear') and (h < x.shape[2])
    return F.interpolate(x, size=(h, w), mode=mode, align_corners=False, antialias=aa).clamp(0, 1)


def gauss_blur(x, sigma):
    r = max(1, int(math.ceil(4 * sigma)))
    t = torch.arange(-r, r + 1, device=x.device, dtype=torch.float32)
    k = torch.exp(-0.5 * (t / sigma) ** 2)
    k = (k / k.sum())
    c = x.shape[1]
    xp = F.pad(x, (r, r, r, r), mode='replicate')
    xp = F.conv2d(xp, k.view(1, 1, 1, -1).repeat(c, 1, 1, 1), groups=c)
    xp = F.conv2d(xp, k.view(1, 1, -1, 1).repeat(c, 1, 1, 1), groups=c)
    return xp


def q8(x):
    return torch.round(x.clamp(0, 1) * 255.0) / 255.0


def make_sets(seed=0, src='kodak'):
    """Returns dict name -> (degraded, gt). GT = source downscaled 2x (crisp, native-like)."""
    src = load_src(src)
    H, W = src.shape[2] // 2, src.shape[3] // 2
    gt = q8(resize(src, H, W))
    g = torch.Generator(device=DEV).manual_seed(seed)
    sets = {}
    sets['blur0.6'] = q8(gauss_blur(gt, 0.6))
    sets['blur0.9'] = q8(gauss_blur(gt, 0.9))
    sets['up67_bilin'] = q8(resize(resize(src, round(H / 1.5), round(W / 1.5)), H, W, 'bilinear'))
    sets['up50_bicub'] = q8(resize(resize(src, H // 2, W // 2), H, W, 'bicubic'))
    n = torch.randn(gt.shape, generator=g, device=DEV) * 0.012
    sets['blur0.7_noise'] = q8(gauss_blur(gt, 0.7) + n)
    sets['sharp_src'] = gt.clone()
    return {k: (v, gt) for k, v in sets.items()}


# ---------------------------------------------------------------- metrics
_lp = None


def lpips_score(x, y):
    global _lp
    if _lp is None:
        import lpips
        _lp = lpips.LPIPS(net='alex', verbose=False).to(DEV).eval()
    with torch.no_grad():
        return _lp(x * 2 - 1, y * 2 - 1).mean().item()


def _ssim_map(x, y):
    C1, C2 = 0.01 ** 2, 0.03 ** 2
    mu_x, mu_y = gauss_blur(x, 1.5), gauss_blur(y, 1.5)
    sxx = gauss_blur(x * x, 1.5) - mu_x ** 2
    syy = gauss_blur(y * y, 1.5) - mu_y ** 2
    sxy = gauss_blur(x * y, 1.5) - mu_x * mu_y
    return ((2 * mu_x * mu_y + C1) * (2 * sxy + C2)) / ((mu_x ** 2 + mu_y ** 2 + C1) * (sxx + syy + C2))


def ssim(x, y):
    lx, ly = (x * LUMA).sum(1, keepdim=True), (y * LUMA).sum(1, keepdim=True)
    return _ssim_map(lx, ly).mean().item()


def psnr(x, y):
    return (10 * torch.log10(1.0 / ((x - y) ** 2).mean(dim=(1, 2, 3)))).mean().item()


def halo(x, gt):
    """Mean overshoot of output luma beyond the GT 3x3 local range (x1000). 0 = no ringing beyond true content."""
    lx, lg = (x * LUMA).sum(1, keepdim=True), (gt * LUMA).sum(1, keepdim=True)
    p = F.pad(lg, (1, 1, 1, 1), mode='replicate')
    mx = F.max_pool2d(p, 3, 1)
    mn = -F.max_pool2d(-p, 3, 1)
    return ((lx - mx).clamp(min=0) + (mn - lx).clamp(min=0)).mean().item() * 1000


def evaluate(fn, sets, keys=None):
    out = {}
    with torch.no_grad():
        for k, (deg, gt) in sets.items():
            if keys and k not in keys:
                continue
            y = q8(fn(deg))
            out[k] = dict(lpips=lpips_score(y, gt), ssim=ssim(y, gt), psnr=psnr(y, gt), halo=halo(y, gt))
    return out


# ---------------------------------------------------------------- noise & temporal probes
def noise_gain(fn, sigma=0.02, seed=1):
    """Std of output / std of input on flat mid-grey + iid noise (luma). Lower = less grain amplification."""
    g = torch.Generator(device=DEV).manual_seed(seed)
    x = (0.45 + torch.randn((1, 3, 256, 256), generator=g, device=DEV) * sigma).clamp(0, 1)
    with torch.no_grad():
        y = fn(x)
    lx, ly = (x * LUMA).sum(1), (y * LUMA).sum(1)
    return (ly.std() / lx.std()).item()


def edge_probe(fn, sigma=0.7, lo=0.2, hi=0.8):
    """Slanted step edge (5 deg, so all sub-pixel phases occur), blurred by sigma, 8-bit.
    Returns (10-90% rise width in px, overshoot % of step). Lower width = sharper; lower overshoot = fewer halos."""
    H = W = 128
    yy, xx = torch.meshgrid(torch.arange(H * 8, device=DEV, dtype=torch.float32), torch.arange(W * 8, device=DEV, dtype=torch.float32), indexing='ij')
    ang = math.radians(5.0)
    dist = (xx - W * 4) * math.cos(ang) + (yy - H * 4) * math.sin(ang)
    hr = torch.where(dist > 0, hi, lo).view(1, 1, H * 8, W * 8).repeat(1, 3, 1, 1)
    img = F.avg_pool2d(hr, 8)
    x = q8(gauss_blur(img, sigma))
    with torch.no_grad():
        y = (fn(x) * LUMA).sum(1)[0]
    # project every pixel onto signed distance from edge and build a supersampled edge profile
    yy, xx = torch.meshgrid(torch.arange(H, device=DEV, dtype=torch.float32), torch.arange(W, device=DEV, dtype=torch.float32), indexing='ij')
    d = ((xx + 0.5 - W / 2) * math.cos(ang) + (yy + 0.5 - H / 2) * math.sin(ang))
    m = (yy > 16) & (yy < H - 16)
    d, v = d[m], y[m]
    bins = torch.round(d * 4) / 4
    prof = {}
    for b in torch.unique(bins):
        if abs(b) <= 6:
            prof[b.item()] = v[bins == b].mean().item()
    ks = sorted(prof)
    vals = [prof[k] for k in ks]
    step = hi - lo
    def cross(level):
        for i in range(len(ks) - 1):
            if vals[i] <= level < vals[i + 1]:
                return ks[i] + (level - vals[i]) / (vals[i + 1] - vals[i]) * (ks[i + 1] - ks[i])
        return float('nan')
    width = cross(lo + 0.9 * step) - cross(lo + 0.1 * step)
    over = max(0.0, max(vals) - hi) + max(0.0, lo - min(vals))
    return width, over / step * 100


_temporal_cache = {}


def temporal_sequence(n_frames=16, step=(0.25, 0.10), n_imgs=8, src='kodak'):
    """Camera pan over Kodak. Input frames = aliased render (point-sampled 2x-res, light TAA-like blur).
    Reference frames = properly antialiased render. Returns (inputs[T], refs[T])."""
    key = (n_frames, step, n_imgs, src)
    if key in _temporal_cache:
        return _temporal_cache[key]
    src = load_src(src)[:n_imgs]
    N, C, H, W = src.shape
    h, w = H // 2, W // 2
    ins, refs = [], []
    for t in range(n_frames):
        dx, dy = step[0] * t * 2, step[1] * t * 2  # in source pixels
        theta = torch.tensor([[1, 0, 2 * dx / W], [0, 1, 2 * dy / H]], device=DEV, dtype=torch.float32)
        grid = F.affine_grid(theta.unsqueeze(0).repeat(N, 1, 1), (N, C, H, W), align_corners=False)
        sh = F.grid_sample(src, grid, mode='bicubic', padding_mode='border', align_corners=False).clamp(0, 1)
        refs.append(q8(resize(sh, h, w)))
        alias = sh[:, :, 0::2, 0::2]  # point sampling: aliased like a no-AA renderer
        ins.append(q8(gauss_blur(alias, 0.5)))
    _temporal_cache[key] = (ins, refs)
    return ins, refs


def temporal_flicker(fn, crop=8, src='kodak'):
    """Excess temporal change vs reference (x1000): mean |d/dt out - d/dt ref| in luma. Lower = more stable."""
    ins, refs = temporal_sequence(src=src)
    with torch.no_grad():
        outs = [(q8(fn(x)) * LUMA).sum(1) for x in ins]
    rl = [(r * LUMA).sum(1) for r in refs]
    s = 0.0
    for t in range(len(outs) - 1):
        d = (outs[t + 1] - outs[t]) - (rl[t + 1] - rl[t])
        s += d[:, crop:-crop, crop:-crop].abs().mean().item()
    return s / (len(outs) - 1) * 1000
