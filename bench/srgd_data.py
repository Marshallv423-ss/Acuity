"""SRGD GameEngineData (Hugging Face epishchik/SRGD, Apache-2.0): Unreal Engine scenes rendered separately at 270p, 360p,
540p and 1080p. Only the val archives of four scenes are used, 540p (input) and 1080p (reference), extracted to
bench/ext/srgd/<Scene>/val-<res>/ (local, not tracked). Protocol pre-registered in research/P17_RESEARCH.md before the
data was downloaded: split "srgd_test", run once.

Input = the 540p render upscaled 2x with torch bicubic (align_corners=False, antialias=False), i.e. a fixed spatial
upscaler at the Performance-mode ratio. Frames pair by file name. Per scene, 8 frames spread evenly over the sorted
list; each frame gives three 512x512 tiles (x 192, 704, 1216; y 284) cut with 16 px margins. Each tile's reference is
aligned by phase correlation and accepted with the fh6_data rule (shift <= 1 px, low-pass RMSE <= 6 codes)."""
from pathlib import Path
import numpy as np, torch
import torch.nn.functional as F
from PIL import Image
from fh6_data import phase_shift, fourier_shift, _blur

ROOT = Path(__file__).parent / "ext" / "srgd"
SCENES = ("SubwaySequencer", "RealisticRendering", "SunTemple", "ASCTeuthisan")  # srgd_test (spent; development data since the S cycle)
HOLDOUT = ("MLDeformerSample", "ParticleEffects", "StylizedRendering", "ActionRPG")  # srgd_holdout: chosen as the 4 smallest unused val sets, before download
SPLITS = {"srgd_test": SCENES, "srgd_holdout": HOLDOUT}
EXT = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp")
M, T, PER_SCENE = 16, 512, 8
TILES = [(x, 284) for x in (192, 704, 1216)]


def _files(scene, res):
    d = ROOT / scene / f"val-{res}"
    return {p.stem: p for p in d.rglob("*") if p.suffix.lower() in EXT}


def _img(p): return torch.from_numpy(np.asarray(Image.open(p).convert("RGB"), np.float32) / 255).permute(2, 0, 1)


def upscale(lr):
    return F.interpolate(lr[None], scale_factor=2, mode="bicubic", align_corners=False, antialias=False)[0].clamp(0, 1)


def load(split="srgd_test", info=None):
    for scene in SPLITS[split]:
        lo, hi = _files(scene, "540p"), _files(scene, "1080p")
        names = sorted(set(lo) & set(hi))
        assert names, f"no paired frames for {scene} under {ROOT}"
        picks = sorted({names[int(round(i * (len(names) - 1) / (PER_SCENE - 1)))] for i in range(PER_SCENE)})
        ds, rs = [], []
        for n in picks:
            r = _img(hi[n]); d = upscale(_img(lo[n]))
            assert d.shape == r.shape == (3, 1080, 1920), (scene, n, tuple(d.shape), tuple(r.shape))
            for x, y in TILES:
                td, tr = d[:, y - M:y + T + M, x - M:x + T + M], r[:, y - M:y + T + M, x - M:x + T + M]
                dy, dx = phase_shift(td, tr)
                tr = fourier_shift(tr, -dy, -dx).clamp(0, 1)
                lp = 255 * float((_blur(td[None]) - _blur(tr[None]))[..., M:-M, M:-M].square().mean().sqrt())
                ok = abs(dy) <= 1 and abs(dx) <= 1 and lp <= 6
                if info is not None: info.append({"scene": scene, "frame": n, "tile": (x, y), "dy": dy, "dx": dx, "lowpass_rmse": lp, "accepted": ok})
                if ok: ds.append(td[:, M:-M, M:-M]); rs.append(tr[:, M:-M, M:-M])
        if ds: yield f"srgd/{scene}", torch.stack(ds), torch.stack(rs)


if __name__ == "__main__":  # acceptance report only (no method is evaluated): python srgd_data.py [split]
    info = []
    import sys
    split = sys.argv[1] if len(sys.argv) > 1 else "srgd_test"
    for key, d, r in load(split, info=info): print(key, tuple(d.shape))
    for s in SPLITS[split]:
        a = [i for i in info if i["scene"] == s]
        print(s, sum(i["accepted"] for i in a), "/", len(a), "tiles accepted; max |shift|",
              round(max(max(abs(i["dy"]), abs(i["dx"])) for i in a), 3), "max lp", round(max(i["lowpass_rmse"] for i in a), 2))
