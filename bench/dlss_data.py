"""Dawnwalker DLSS Balanced vs DLAA (native), 2560x1440, captured by the user 2026-12-01 with ReShade SaveBeforeShot
(Before = game output without ReShade). 6 scenes, each a DLSS and a DLAA shot from a standing position; frame
generation off. Files: research/ingame/dlss/{dlss,dlaa} (local, not tracked). Split "dlss_test" only (fresh, run once
per frozen version). Scene region x 256-2304, y 256-1280 (avoids the HUD) cut into eight 512x512 tiles; each tile's
reference is aligned by phase correlation and accepted with the fh6_data rule (shift <= 1 px, low-pass RMSE <= 6 codes)."""
from pathlib import Path
import glob
import torch
from fh6_data import _img, phase_shift, fourier_shift, _blur

ROOT = Path(__file__).parent / "research" / "ingame" / "dlss"
PAIRS = [("3", "2"), ("4", "5"), ("7", "6"), ("8", "9"), ("11", "10"), ("12", "13")]  # (dlss shot, dlaa shot)
M = 16


def _load(sub, n):
    return _img(open(glob.glob(str(ROOT / sub / f"*_{n} Before.png"))[0], "rb").read())


def load(split="dlss_test", info=None):
    assert split == "dlss_test"
    for i, (a, b) in enumerate(PAIRS):
        d, r = _load("dlss", a), _load("dlaa", b)
        ds, rs = [], []
        for y in (256, 768):
            for x in (256, 768, 1280, 1792):
                td, tr = d[:, y - M:y + 512 + M, x - M:x + 512 + M], r[:, y - M:y + 512 + M, x - M:x + 512 + M]
                dy, dx = phase_shift(td, tr)
                tr = fourier_shift(tr, -dy, -dx).clamp(0, 1)
                lp = 255 * float((_blur(td[None]) - _blur(tr[None]))[..., M:-M, M:-M].square().mean().sqrt())
                ok = abs(dy) <= 1 and abs(dx) <= 1 and lp <= 6
                if info is not None: info.append({"scene": i + 1, "tile": (x, y), "dy": dy, "dx": dx, "lowpass_rmse": lp, "accepted": ok})
                if ok: ds.append(td[:, M:-M, M:-M]); rs.append(tr[:, M:-M, M:-M])
        if ds: yield f"dlss/scene{i + 1}", torch.stack(ds), torch.stack(rs)
