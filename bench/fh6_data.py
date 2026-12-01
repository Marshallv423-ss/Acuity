"""FH6 Temporal Upscaling Benchmark (Hugging Face Botya/FH6-Temporal-Upscaling-Benchmark, CC BY-NC 4.0, downloaded
2026-12-01 to bench/ext/fh6, not redistributed). Forza Horizon 6: AMD FSR 4.1.1 output (input) vs native TAA (reference),
512x512 lossless crops of 1080p captures, 7 clips x <=150 frames, with stored sub-pixel offsets.

Splits (frozen 2026-12-01, before any evaluation): fh6_dev = Clip_01-03 (diagnosis/selection), fh6_test = Clip_05, 06, 08
(run once per frozen version). Clip_04_Benchmark_Failed is excluded (named failed by the authors, 141 frames).
Alignment: the reference is shifted onto the input by a Fourier phase shift from our own phase correlation (the stored
offsets are reported for comparison), then 16 px margins are cropped (480x480). Frames are accepted only if the
estimated shift is <= 1 px and the Gaussian(sigma 2) low-pass RMSE after alignment is <= 6 codes (rule fixed from
input/reference statistics before any method was evaluated); per_clip frames are spread evenly over accepted frames."""
import io
from pathlib import Path
import numpy as np, torch
import pyarrow.parquet as pq
import torch.nn.functional as F
from PIL import Image

ROOT = Path(__file__).parent / "ext" / "fh6"
SPLITS = {"fh6_dev": ("Clip_01_Benchmark", "Clip_02_Benchmark", "Clip_03_Benchmark"),
          "fh6_test": ("Clip_05_Benchmark", "Clip_06_Benchmark", "Clip_08_Benchmark")}
MARGIN = 16


def _rows(clips):
    for f in sorted(ROOT.glob("train-*.parquet")):
        t = pq.read_table(f).to_pydict()
        for i, c in enumerate(t["clip_id"]):
            if c in clips:
                yield c, t["frame_index"][i], t["fsr_upscaled"][i]["bytes"], t["taa_ground_truth"][i]["bytes"], t["x_shift_pixels"][i], t["y_shift_pixels"][i]


def _img(b): return torch.from_numpy(np.asarray(Image.open(io.BytesIO(b)).convert("RGB"), np.float32) / 255).permute(2, 0, 1)


def phase_shift(a, b):
    """Sub-pixel shift (dy, dx) such that b(x) ~= a(x - d): phase correlation peak + parabolic refinement (luma)."""
    la, lb = (t.mean(0) for t in (a, b))
    w = torch.hann_window(la.shape[0])[:, None] * torch.hann_window(la.shape[1])[None]
    A, B = torch.fft.fft2((la - la.mean()) * w), torch.fft.fft2((lb - lb.mean()) * w)
    R = B * A.conj(); R = R / (R.abs() + 1e-9)
    r = torch.fft.ifft2(R).real
    py, px = np.unravel_index(int(r.argmax()), r.shape)
    def sub(m, p, axis):
        n = r.shape[axis]; g = lambda k: float(r[(p + k) % n, px] if axis == 0 else r[py, (p + k) % n])
        y0, y1, y2 = g(-1), g(0), g(1); den = y0 - 2 * y1 + y2
        off = 0.5 * (y0 - y2) / den if abs(den) > 1e-12 else 0.0
        v = p + off
        return v - n if v > n / 2 else v
    return sub(r, py, 0), sub(r, px, 1)


def fourier_shift(x, dy, dx):
    h, w = x.shape[-2:]
    fy = torch.fft.fftfreq(h)[:, None]; fx = torch.fft.fftfreq(w)[None]
    ph = torch.exp(-2j * np.pi * (fy * dy + fx * dx))
    return torch.fft.ifft2(torch.fft.fft2(x) * ph).real


def _blur(x, s=2.0):
    r = int(3 * s); t = torch.arange(-r, r + 1, dtype=x.dtype); k = torch.exp(-t * t / (2 * s * s)); k = k / k.sum()
    x = F.conv2d(F.pad(x, (r, r, 0, 0), mode="replicate"), k.view(1, 1, 1, -1).expand(x.shape[1], 1, 1, -1), groups=x.shape[1])
    return F.conv2d(F.pad(x, (0, 0, r, r), mode="replicate"), k.view(1, 1, -1, 1).expand(x.shape[1], 1, -1, 1), groups=x.shape[1])


def load(split, per_clip=8, info=None):
    """Yields (key, dist, ref) as (N,3,480,480) tensors; ref aligned onto dist."""
    m = MARGIN
    for clip in SPLITS[split]:
        acc = []
        for _, fi, fb, tb, sx, sy in sorted(_rows({clip}), key=lambda r: r[1]):
            d, r = _img(fb), _img(tb)
            dy, dx = phase_shift(d, r)  # r ~= d shifted by (dy, dx)
            r = fourier_shift(r, -dy, -dx).clamp(0, 1)
            lp = 255 * float((_blur(d[None]) - _blur(r[None]))[..., m:-m, m:-m].square().mean().sqrt())
            if abs(dy) <= 1 and abs(dx) <= 1 and lp <= 6:
                acc.append((fi, d[:, m:-m, m:-m], r[:, m:-m, m:-m], {"clip": clip, "frame": fi, "dy": dy, "dx": dx, "stored_x": sx, "stored_y": sy, "lowpass_rmse": lp}))
        picks = sorted({int(round(i * (len(acc) - 1) / (per_clip - 1))) for i in range(per_clip)})
        if info is not None: info.extend(acc[k][3] for k in picks)
        yield f"fh6/{clip}", torch.stack([acc[k][1] for k in picks]), torch.stack([acc[k][2] for k in picks])
