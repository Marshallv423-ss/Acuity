"""Arm Neural Graphics Dataset, NSS test sequence (Hugging Face Arm/neural-graphics-dataset, Arm AI Model Community
License; downloaded 2026-12-02 with the owner's approval to bench/ext/arm/nss_test, not redistributed).
Unreal Engine Amazon Lumberyard Bistro, 100 frames: jittered 960x540 linear-HDR colour, depth and motion, and the
1920x1080 linear-HDR reference. Read with numpy (safetensors layout: u64 header length, JSON header, raw arrays)."""
import json, struct
from pathlib import Path
import numpy as np
import torch

FILE = Path(__file__).parent / "ext" / "arm" / "nss_test" / "test_full_resolution_sample.safetensors"
SHA256 = "75ba4530e52c292c61919e18150dfc0c316a69dcecc128511cf8c3e3959b4152"
_DT = {"F16": np.float16, "F32": np.float32, "I64": np.int64, "I32": np.int32, "BOOL": np.bool_}


class Seq:
    def __init__(self, path=FILE):
        with open(path, "rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            self.header = json.loads(f.read(n))
        self.base = 8 + n
        self.mm = np.memmap(path, dtype=np.uint8, mode="r")
        self.frames = int(self.header["__metadata__"]["Length"])

    def get(self, key, i=None):
        """Tensor `key` (all frames, or frame i) as a numpy array."""
        h = self.header[key]; a, b = h["data_offsets"]; dt = np.dtype(_DT[h["dtype"]]); shape = h["shape"]
        if i is None:
            return np.frombuffer(self.mm[self.base + a:self.base + b], dt).reshape(shape)
        per = (b - a) // shape[0]
        return np.frombuffer(self.mm[self.base + a + i * per:self.base + a + (i + 1) * per], dt).reshape(shape[1:])


# Conventions (measured 2026-12-02 on the reference frames, before any method ran): `motion` and `jitter` are stored
# as (y, x). The previous frame is sampled at p - motion (hr pixels; warp error 0.006 vs 0.031 unwarped), and the
# low-res sample of pixel (i, j) lies at its centre + (jitter_x, jitter_y) low-res pixels.
#
# TAAU (Acuity's own textbook temporal upsampler, fixed before any sharpener ran on this data; P17_RESEARCH.md):
#   working space r = e*x / (1 + e*x) per channel (e = exposure); display = sRGB OETF of r, 8-bit (input and reference alike);
#   current estimate C(p) = Gaussian-weighted mean of the 3x3 low-res samples around p at their jittered positions
#   (sigma SIGMA hr px), confidence q = the largest weight; history = bicubic reprojection of the previous output at
#   p - motion, clamped to the min/max box of the 3x3 low-res neighbourhood; output = lerp(history, C, ALPHA0 + ALPHA1*q).
SIGMA, ALPHA0, ALPHA1 = 0.8, 0.02, 0.2


def _srgb(r): return torch.where(r <= 0.0031308, 12.92 * r, 1.055 * r.clamp_min(0.0031308) ** (1 / 2.4) - 0.055)


def taau(seq=None, frames=None, sigma=None, alpha0=None, alpha1=None, device="cuda"):
    """Yields (frame index, TAAU display image (3,1080,1920), reference display image) for every frame (from frame 0)."""
    import torch.nn.functional as F
    seq = seq or Seq(); sigma = SIGMA if sigma is None else sigma
    a0 = ALPHA0 if alpha0 is None else alpha0; a1 = ALPHA1 if alpha1 is None else alpha1
    e = float(seq.get("exposure", 0).reshape(-1)[0])
    h, w = (int(v) for v in seq.get("render_size", 0)); H, W = 2 * h, 2 * w
    tm = lambda x: (e * x) / (1 + e * x)
    yy, xx = torch.meshgrid(torch.arange(H, device=device, dtype=torch.float32), torch.arange(W, device=device, dtype=torch.float32), indexing="ij")
    px, py = xx + 0.5, yy + 0.5  # hr pixel centres
    li, lj = (yy // 2).long(), (xx // 2).long()  # low-res pixel containing p
    hist = None
    for t in range(frames or seq.frames):
        c = tm(torch.from_numpy(seq.get("colour_linear", t).astype(np.float32)).to(device))
        jy, jx = (float(v) for v in seq.get("jitter", t).reshape(2))
        num = torch.zeros(3, H, W, device=device); den = torch.zeros(H, W, device=device); q = torch.zeros(H, W, device=device)
        lo = torch.full((3, H, W), 1e9, device=device); hi = torch.full((3, H, W), -1e9, device=device)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                i, j = (li + di).clamp(0, h - 1), (lj + dj).clamp(0, w - 1)
                sx, sy = (j.float() + 0.5 + jx) * 2, (i.float() + 0.5 + jy) * 2
                wgt = torch.exp(-((px - sx) ** 2 + (py - sy) ** 2) / (2 * sigma * sigma))
                v = c[:, i, j]
                num += wgt * v; den += wgt; q = torch.maximum(q, wgt)
                lo = torch.minimum(lo, v); hi = torch.maximum(hi, v)
        cur = num / den.clamp_min(1e-8)
        if hist is None:
            out = cur
        else:
            mv = torch.from_numpy(seq.get("motion", t).astype(np.float32)).to(device)
            g = torch.stack(((px - mv[1]) / W * 2 - 1, (py - mv[0]) / H * 2 - 1), -1)[None]
            rep = F.grid_sample(hist[None], g, mode="bicubic", padding_mode="border", align_corners=False)[0]
            rep = torch.minimum(torch.maximum(rep, lo), hi)
            alpha = (a0 + a1 * q).clamp(0, 1)
            out = rep + alpha * (cur - rep)
        hist = out
        ref = tm(torch.from_numpy(seq.get("ground_truth_linear", t).astype(np.float32)).to(device))
        yield t, _srgb(out.clamp(0, 1)), _srgb(ref.clamp(0, 1))


# Evaluation split (fixed before any sharpener ran): 8 frames evenly spaced over 20..99 (history settled), the three
# 512x512 tiles of srgd_data.TILES, 8-bit quantized, each accepted with the fh6_data rule (shift <= 1 px, low-pass
# RMSE <= 6 codes) after phase-correlation alignment of the reference. One group: "bistro".
EVAL_FRAMES = [int(round(20 + k * 79 / 7)) for k in range(8)]


def load(split="arm_test", info=None):
    from fh6_data import phase_shift, fourier_shift, _blur
    from srgd_data import TILES
    q8 = lambda x: (x * 255).round() / 255
    ds, rs = [], []
    for t, d, r in taau(frames=max(EVAL_FRAMES) + 1):
        if t not in EVAL_FRAMES: continue
        d, r = q8(d).cpu(), q8(r).cpu()
        for x, y in TILES:
            td, tr = d[:, y:y + 512, x:x + 512], r[:, y:y + 512, x:x + 512]
            dy, dx = phase_shift(td, tr)
            tr = fourier_shift(tr, -dy, -dx).clamp(0, 1)
            lp = 255 * float((_blur(td[None]) - _blur(tr[None]))[..., 16:-16, 16:-16].square().mean().sqrt())
            ok = abs(dy) <= 1 and abs(dx) <= 1 and lp <= 6
            if info is not None: info.append({"frame": t, "tile": x, "dy": dy, "dx": dx, "lowpass_rmse": lp, "accepted": ok})
            if ok: ds.append(td[:, 16:-16, 16:-16]); rs.append(tr[:, 16:-16, 16:-16])
    if ds: yield "arm/bistro", torch.stack(ds), torch.stack(rs)


NSS_OUT = Path(__file__).parent / "ext" / "arm" / "nss_out"


def load_nss(split="arm_nss", info=None):
    """Arm NSS output (input) vs NSS's own reference, both in NSS's tonemapped space (Reinhard of exposure * linear)
    -> sRGB OETF -> 8 bit, from _nss_run.py. Same frames, tiles and acceptance rule as load() (fixed before any method)."""
    from fh6_data import phase_shift, fourier_shift, _blur
    from srgd_data import TILES
    q8 = lambda x: (x * 255).round() / 255
    ds, rs = [], []
    for t in EVAL_FRAMES:
        d = q8(_srgb(torch.from_numpy(np.load(NSS_OUT / f"pred_{t:03d}.npy").astype(np.float32).squeeze()).clamp(0, 1)))
        r = q8(_srgb(torch.from_numpy(np.load(NSS_OUT / f"gt_{t:03d}.npy").astype(np.float32).squeeze()).clamp(0, 1)))
        for x, y in TILES:
            td, tr = d[:, y:y + 512, x:x + 512], r[:, y:y + 512, x:x + 512]
            dy, dx = phase_shift(td, tr)
            tr = fourier_shift(tr, -dy, -dx).clamp(0, 1)
            lp = 255 * float((_blur(td[None]) - _blur(tr[None]))[..., 16:-16, 16:-16].square().mean().sqrt())
            ok = abs(dy) <= 1 and abs(dx) <= 1 and lp <= 6
            if info is not None: info.append({"frame": t, "tile": x, "dy": dy, "dx": dx, "lowpass_rmse": lp, "accepted": ok})
            if ok: ds.append(td[:, 16:-16, 16:-16]); rs.append(tr[:, 16:-16, 16:-16])
    if ds: yield "arm/bistro_nss", torch.stack(ds), torch.stack(rs)


if __name__ == "__main__":  # acceptance report only (no method)
    info = []
    for k, d, r in load(info=info): print(k, tuple(d.shape))
    for i in info: print(i)
