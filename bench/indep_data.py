"""Independent validation set (Claude, phase 3). FROZEN before any frame-adaptive fitting: do not change the
degradations after results exist; record this file's SHA-256 in research/STATUS.md.

Sources: 24 Kodak + 24 Urban100 images (never used by the BSDS protocol), area-downscaled 2x for a crisp,
native-like truth, then centre-cropped to 256x256. Degradations differ from restoration_data.py in kernel,
parameter and resampler so a model fitted on BSDS train cannot match them by construction."""
import glob
import math
import os
from collections import OrderedDict

import cv2
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

from common import gauss_blur, q8
from restoration_data import offset

ROOT = os.path.dirname(os.path.abspath(__file__))
SIZE = 256
SEED = 90917

FAMILIES = OrderedDict([
    ("sharp", ("native",)),
    ("blur", ("gauss0.6", "gauss0.9", "gauss1.4", "disc1.0", "disc1.5", "motion3", "taa8")),
    ("upscale", ("area60_bilinear", "lanczos70_bicubic", "bilinear80_lanczos", "area50_bicubic")),
    ("noise", ("gauss0.8_luma", "gauss0.5_rgb", "gauss1.0_grain")),
    ("alias", ("point75_bilinear",)),
])


def _area_half(a):
    h, w = a.shape[:2]
    return cv2.resize(a, (w // 2, h // 2), interpolation=cv2.INTER_AREA)


def _crop(a):
    h, w = a.shape[:2]
    y0, x0 = (h - SIZE) // 2, (w - SIZE) // 2
    return a[y0:y0 + SIZE, x0:x0 + SIZE]


def load_truth(device="cuda"):
    files = sorted(glob.glob(os.path.join(ROOT, "ext", "kodak", "*.png")))
    files += sorted(glob.glob(os.path.join(ROOT, "ext", "urban100", "Urban100_HR", "*.png")))[::4][:24]
    imgs = []
    for p in files:
        a = np.asarray(Image.open(p).convert("RGB"), dtype=np.float32) / 255.0
        imgs.append(_crop(_area_half(a)))
    x = torch.from_numpy(np.stack(imgs)).permute(0, 3, 1, 2).to(device)
    return [os.path.basename(f) for f in files], q8(x)


def _conv(x, k):
    k = k / k.sum()
    r = k.shape[-1] // 2
    c = x.shape[1]
    return F.conv2d(F.pad(x, (r,) * 4, mode="replicate"), k.view(1, 1, *k.shape).repeat(c, 1, 1, 1), groups=c)


def disc(x, radius):
    n = int(math.ceil(radius)) + 1
    t = torch.arange(-n, n + 1, device=x.device, dtype=torch.float32)
    yy, xx = torch.meshgrid(t, t, indexing="ij")
    # Anti-aliased disc: 4x4 supersampled coverage.
    s = torch.linspace(-0.375, 0.375, 4, device=x.device)
    cov = sum(((xx + a) ** 2 + (yy + b) ** 2 <= radius * radius).float() for a in s for b in s) / 16
    return _conv(x, cov)


def motion(x, length, angle_deg):
    n = int(math.ceil(length / 2)) + 1
    t = torch.arange(-n, n + 1, device=x.device, dtype=torch.float32)
    yy, xx = torch.meshgrid(t, t, indexing="ij")
    a = math.radians(angle_deg)
    along = xx * math.cos(a) + yy * math.sin(a)
    across = -xx * math.sin(a) + yy * math.cos(a)
    k = (along.abs() <= length / 2).float() * torch.exp(-0.5 * (across / 0.35) ** 2)
    return _conv(x, k)


def taa8(x):
    """8-sample Halton(2,3) jitter, bilinear resolve, different from the BSDS 4-sample bicubic pattern."""
    def halton(i, b):
        f, r = 1.0, 0.0
        while i > 0:
            f /= b
            r += f * (i % b)
            i //= b
        return r
    frames = []
    for i in range(1, 9):
        dx, dy = halton(i, 2) - 0.5, halton(i, 3) - 0.5
        sample = offset(x, dx, dy, "bilinear").clamp(0, 1)
        frames.append(offset(sample, -dx, -dy, "bilinear"))
    return torch.stack(frames).mean(0)


def _cv_resize(x, size, interp):
    w, h = size
    out = np.stack([cv2.resize(a, (w, h), interpolation=interp) for a in x.permute(0, 2, 3, 1).cpu().numpy()])
    return torch.from_numpy(out).permute(0, 3, 1, 2).to(x.device).clamp(0, 1)


def rescale(x, scale, down, up):
    h, w = x.shape[-2:]
    lr = q8(_cv_resize(x, (round(w * scale), round(h * scale)), down))
    return _cv_resize(lr, (w, h), up)


def noise(x, channels):
    g = torch.Generator(device="cpu").manual_seed(SEED + channels)
    return torch.randn((x.shape[0], channels, *x.shape[-2:]), generator=g).to(x.device)


def degrade(x, family, name):
    if family == "sharp":
        return x
    if family == "blur":
        if name.startswith("gauss"):
            return q8(gauss_blur(x, float(name[5:])))
        if name.startswith("disc"):
            return q8(disc(x, float(name[4:])))
        if name == "motion3":
            return q8(motion(x, 3.0, 30.0))
        if name == "taa8":
            return q8(taa8(x))
    if family == "upscale":
        m = {"area60_bilinear": (0.60, cv2.INTER_AREA, cv2.INTER_LINEAR),
             "lanczos70_bicubic": (0.70, cv2.INTER_LANCZOS4, cv2.INTER_CUBIC),
             "bilinear80_lanczos": (0.80, cv2.INTER_LINEAR, cv2.INTER_LANCZOS4),
             "area50_bicubic": (0.50, cv2.INTER_AREA, cv2.INTER_CUBIC)}[name]
        return q8(rescale(x, *m))
    if family == "noise":
        if name == "gauss0.8_luma":
            return q8(gauss_blur(x, 0.8) + 0.012 * noise(x, 1))
        if name == "gauss0.5_rgb":
            return q8(gauss_blur(x, 0.5) + 0.018 * noise(x, 3))
        if name == "gauss1.0_grain":
            n = noise(x, 1)
            y = gauss_blur(x, 1.0)
            return q8(y + 0.03 * (0.5 * n + 0.8 * gauss_blur(n, 0.6)) * (0.4 + 1.6 * y * (1 - y)))
    if family == "alias":
        h, w = x.shape[-2:]
        lr = offset(x, 0.31, 0.17, "nearest")
        lr = F.interpolate(lr, size=(round(h * 0.75), round(w * 0.75)), mode="nearest")
        return q8(F.interpolate(lr, size=(h, w), mode="bilinear", align_corners=False))
    raise ValueError(f"{family}/{name}")


def datasets():
    ids, truth = load_truth()
    inputs = [(f, n, degrade(truth, f, n).cpu()) for f in FAMILIES for n in FAMILIES[f]]
    return ids, truth, inputs


if __name__ == "__main__":
    ids, truth, inputs = datasets()
    print(len(ids), tuple(truth.shape))
    for f, n, x in inputs:
        err = (x.cuda() - truth).square().mean().sqrt().item()
        print(f"{f}/{n}: rmse {err:.4f}")
