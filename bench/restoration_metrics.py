"""Per-original, paired metrics. All spatial measurements use the same native pixels."""
from pathlib import Path
import sys

import numpy as np
import torch
import torch.nn.functional as F

from common import _ssim_map, gauss_blur
from shader_ref import luma

EXTRA = Path(__file__).resolve().parent / "ext" / "metrics"
if EXTRA.is_dir():
    sys.path.insert(0, str(EXTRA))


def gradient(x):
    return x[..., 1:, 1:] - x[..., 1:, :-1], x[..., 1:, 1:] - x[..., :-1, 1:]


def mean_square(x):
    return x.square().flatten(1).mean(1)


def rms(x):
    return mean_square(x).sqrt()


def interior(x, border):
    return x[..., border:-border, border:-border] if border else x


def prepare_pair(x, gt, border):
    return interior(x, border), interior(gt, border)


class ImageMetrics:
    def __init__(self, device, perception=True, dists=True, border=8):
        self.border = border
        self.lpips = self.dists = self.ms_ssim = None
        if perception:
            import lpips
            from pytorch_msssim import ms_ssim

            self.lpips = lpips.LPIPS(net="alex", verbose=False).to(device).eval()
            self.ms_ssim = ms_ssim
        if perception and dists:
            from DISTS_pytorch import DISTS
            from DISTS_pytorch import DISTS_pt

            model = DISTS(load_weights=False).eval()
            # The wheel tries sys.prefix/weights.pt by default, which breaks --target.
            weights = torch.load(Path(DISTS_pt.__file__).with_name("weights.pt"), weights_only=True)
            with torch.no_grad():
                model.alpha.copy_(weights["alpha"])
                model.beta.copy_(weights["beta"])
            self.dists = model.to(device)

    @torch.inference_mode()
    def score(self, restored, source):
        x, gt = prepare_pair(restored, source, self.border)
        y, truth = luma(x), luma(gt)
        residual = y - truth
        sx, sy = gradient(residual)
        hp_truth = truth - gauss_blur(truth, 0.85)
        hp_out = y - gauss_blur(y, 0.85)
        # Contrast fidelity of low-amplitude genuine detail. The mask uses GT only here.
        variance = (gauss_blur(truth.square(), 1.5) - gauss_blur(truth, 1.5).square()).clamp_min(0)
        low = (variance > 0.003**2) & (variance < 0.03**2)
        low_error = ((hp_out - hp_truth).square() * low).flatten(1).sum(1)
        low_count = low.flatten(1).sum(1).clamp_min(1)
        chroma = (x - gt - residual)[:, (0, 2)]
        score = {
            "psnr": -10 * mean_square(x - gt).clamp_min(1e-12).log10(),
            "ssim": _ssim_map(y, truth).flatten(1).mean(1),
            "luma_rmse": 1000 * rms(residual),
            "gradient_rmse": 1000 * (0.5 * (mean_square(sx) + mean_square(sy))).sqrt(),
            "detail_rmse": 1000 * rms(hp_out - hp_truth),
            "low_detail_rmse": 1000 * (low_error / low_count).sqrt(),
            "chroma_rmse": 1000 * rms(chroma),
            "texture_db": 20 * ((rms(hp_out) + 1e-6) / (rms(hp_truth) + 1e-6)).log10(),
        }
        truth_pad = F.pad(truth, (1,) * 4, mode="replicate")
        upper = F.max_pool2d(truth_pad, 3, 1)
        lower = -F.max_pool2d(-truth_pad, 3, 1)
        excess = F.relu(y - upper) + F.relu(lower - y)
        score["out_of_range"] = 1000 * excess.flatten(1).mean(1)
        if self.lpips is not None:
            score["lpips"] = self.lpips(2 * x - 1, 2 * gt - 1).reshape(-1)
            score["ms_ssim"] = self.ms_ssim(y, truth, data_range=1.0, size_average=False)
            score.update(spectral(y, truth))
        if self.dists is not None:
            score["dists"] = self.dists(x, gt).reshape(-1)
        return {key: value.cpu().tolist() for key, value in score.items()}


def spectral(y, gt):
    """Hann-windowed relative Fourier residual in two radial bands."""
    h, w = y.shape[-2:]
    window = torch.hann_window(h, device=y.device)[:, None] * torch.hann_window(w, device=y.device)[None]
    fy = torch.fft.fftfreq(h, device=y.device)[:, None]
    fx = torch.fft.rfftfreq(w, device=y.device)[None]
    radius2 = fy.square() + fx.square()
    truth = torch.fft.rfft2(gt * window)
    error = torch.fft.rfft2((y - gt) * window)
    weighting = torch.full_like(radius2, 2.0)
    weighting[:, 0] = 1.0
    if w % 2 == 0:
        weighting[:, -1] = 1.0
    results = {}
    for name, lo, hi in (("frequency_mid", 0.10, 0.25), ("frequency_high", 0.25, 0.71)):
        mask = weighting * ((radius2 >= lo**2) & (radius2 < hi**2))
        num = (error.abs().square() * mask).sum(dim=(-1, -2)).squeeze(1)
        den = (truth.abs().square() * mask).sum(dim=(-1, -2)).squeeze(1)
        results[name] = (num / den.clamp_min(1e-5)).sqrt()
    return results


def distribution(values):
    v = np.asarray(values)
    return {"mean": float(v.mean()), "median": float(np.median(v)), "p05": float(np.quantile(v, 0.05)),
            "p95": float(np.quantile(v, 0.95)), "min": float(v.min()), "max": float(v.max())}


def paired_ci(changes, seed=7573, draws=3000):
    """Percentile bootstrap over source images. Supply per-source aggregate deltas."""
    values = np.asarray(changes)
    rng = np.random.default_rng(seed)
    means = values[rng.integers(0, len(values), size=(draws, len(values)))].mean(axis=1)
    return [float(x) for x in np.quantile(means, [0.025, 0.975])]
