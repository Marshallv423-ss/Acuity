"""Deterministic, source-disjoint images and degradations for Acuity experiments."""
from collections import OrderedDict
import hashlib
from io import BytesIO

import cv2
import numpy as np
from PIL import Image
import torch
import torch.nn.functional as F

from common import DEV, gauss_blur, q8, resize
from prepare_restoration_data import BSDS_IMAGES, COUNTS

SIZE = 256
SEEDS = {"train": 50701, "val": 50702, "test": 50703}
FAMILIES = OrderedDict([
    ("sharp", ("native",)),
    ("blur", ("mild", "moderate", "severe", "box", "anisotropic", "mixed", "linear", "taa")),
    ("upscale", ("bilinear50", "bicubic58", "bilinear67", "lanczos75", "bicubic77", "bicubic83")),
    ("noise", ("chroma", "luminance", "grain", "stochastic", "dither", "specular", "jpeg")),
    ("alias", ("subpixel",)),
])


def source_paths(split, count=None):
    paths = sorted((BSDS_IMAGES / split).glob("*.jpg"))
    if len(paths) != COUNTS[split]:
        raise FileNotFoundError(f"Prepare the {split} split with prepare_restoration_data.py")
    # Any smaller subset is reproducible and independent of content or filename order.
    paths.sort(key=lambda path: hashlib.sha256(f"acuity-1:{path.stem}".encode()).digest())
    return paths if count is None else paths[:count]


def load_sources(paths, size=SIZE, device=DEV):
    images = []
    for path in paths:
        with Image.open(path) as image:
            a = image.convert("RGB")
            if a.width < size or a.height < size:
                raise ValueError(f"Source too small: {path}")
            x0, y0 = (a.width - size) // 2, (a.height - size) // 2
            images.append(np.asarray(a.crop((x0, y0, x0 + size, y0 + size))))
    x = torch.from_numpy(np.stack(images)).permute(0, 3, 1, 2).to(device, dtype=torch.float32)
    return x / 255.0


def srgb_to_linear(x):
    return torch.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055).pow(2.4))


def linear_to_srgb(x):
    return torch.where(x <= 0.0031308, 12.92 * x, 1.055 * x.clamp_min(0).pow(1 / 2.4) - 0.055)


def offset(x, dx, dy, mode="bilinear"):
    n, c, h, w = x.shape
    transform = x.new_tensor(((1, 0, 2 * dx / w), (0, 1, 2 * dy / h))).expand(n, -1, -1)
    grid = F.affine_grid(transform, (n, c, h, w), align_corners=False)
    return F.grid_sample(x, grid, mode=mode, padding_mode="border", align_corners=False)


def jittered_taa(x):
    """Bilinear reverse warp of four subpixel samples, with a small residual phase."""
    frames = []
    for dx, dy in ((-0.375, -0.167), (0.125, 0.167), (-0.125, 0.389), (0.375, -0.389)):
        sample = offset(x, dx, dy, "bicubic").clamp(0, 1)
        frames.append(offset(sample, -dx + 0.06, -dy - 0.035))
    return torch.stack(frames).mean(dim=0)


def pseudo_jpeg(x, quality=42):
    result = []
    for rgb in x.mul(255).round().byte().permute(0, 2, 3, 1).cpu().numpy():
        with BytesIO() as f:
            Image.fromarray(rgb).save(f, format="JPEG", quality=quality, subsampling=2)
            f.seek(0)
            with Image.open(f) as image:
                result.append(np.asarray(image.convert("RGB")))
    return torch.from_numpy(np.stack(result)).to(x.device, dtype=x.dtype).permute(0, 3, 1, 2) / 255


def upscale(x, scale, method):
    h, w = x.shape[-2:]
    lr = q8(resize(x, round(h * scale), round(w * scale)))
    if method == "lanczos":
        up = np.stack([cv2.resize(a, (w, h), interpolation=cv2.INTER_LANCZOS4)
                       for a in lr.permute(0, 2, 3, 1).cpu().numpy()])
        return torch.from_numpy(up).permute(0, 3, 1, 2).to(x.device)
    return resize(lr, h, w, method)


def seeded_noise(x, ids, split, channels=1):
    values = []
    for ident in ids:
        seed = SEEDS[split] + int(ident)
        generator = torch.Generator(device="cpu").manual_seed(seed)
        values.append(torch.randn((channels, *x.shape[-2:]), generator=generator))
    return torch.stack(values).to(x.device, dtype=x.dtype)


def degrade(x, family, name, ids, split):
    """Produce a q8 image at the reference dimensions. Noise is per-original deterministic."""
    if family == "sharp":
        return x
    if family == "upscale":
        return q8(upscale(x, int(name[-2:]) / 100, name[:-2]))
    if family == "alias":
        h, w = x.shape[-2:]
        low = offset(x, 0.24, -0.29, "nearest")[..., ::2, ::2]
        return q8(resize(low, h, w, "bicubic"))
    if family == "blur":
        sigma = {"mild": 0.48, "moderate": 0.72, "severe": 1.15}.get(name)
        if sigma is not None:
            return q8(gauss_blur(x, sigma))
        if name == "box":
            return q8(F.avg_pool2d(F.pad(x, (1,) * 4, mode="replicate"), 3, stride=1))
        if name == "anisotropic":
            return q8(sum(offset(x, t, t * 0.57, "bicubic") for t in (-1.4, -0.7, 0, 0.7, 1.4)) / 5)
        if name == "linear":
            return q8(linear_to_srgb(gauss_blur(srgb_to_linear(x), 0.7)))
        if name == "taa":
            return q8(jittered_taa(x))
        if name == "mixed":
            mask = torch.linspace(0, 1, x.shape[-1], device=x.device).view(1, 1, 1, -1)
            return q8(torch.lerp(x, gauss_blur(x, 1.2), mask))
    if family == "noise":
        y = gauss_blur(x, 0.72)
        if name == "jpeg":
            return pseudo_jpeg(q8(y))
        if name == "chroma":
            noise = seeded_noise(x, ids, split, channels=3)
            luma = (noise * x.new_tensor([0.2126, 0.7152, 0.0722]).view(1, 3, 1, 1)).sum(1, keepdim=True)
            return q8(y + 0.027 * (noise - luma))
        n = seeded_noise(x, ids, split)
        if name == "luminance":
            return q8(y + 0.016 * n)
        if name == "grain":
            grain = 0.7 * n + 0.6 * gauss_blur(n, 0.8)
            return q8(y + 0.042 * grain * (0.3 + 2 * y * (1 - y)))
        if name == "stochastic":
            return q8(y + 0.065 * n * torch.sqrt(y * (1 - y) + 0.015))
        if name == "dither":
            row = torch.arange(x.shape[-2], device=x.device) % 2
            col = torch.arange(x.shape[-1], device=x.device) % 2
            bayer = x.new_tensor(((0.125, 0.625), (0.875, 0.375)))[row[:, None], col]
            return q8((32 * y + bayer).floor() / 32)
        if name == "specular":
            return q8(y + 0.22 * (n > 2.1) * ((y - 0.30) / 0.70).clamp(0, 1))
    raise ValueError(f"Unknown degradation {family}/{name}")


def scenarios(families=FAMILIES):
    return [(family, name) for family in families for name in FAMILIES[family]]
