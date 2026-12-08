"""GameIR SR (Hugging Face LLLebin/GameIR, MIT; CARLA/Unreal Engine, Town05): paired renders at 960x720 and 1920x1440.
Only the mini test SR shard is used (mini_dataset/test/GameIR-SR/GameIR-SR-000000.tar, 1.49 GB, downloaded 2026-12-02
to bench/ext/gameir/ with the owner's approval; read directly from the tar, never extracted). Protocol pre-registered
in research/P17_RESEARCH.md before the download: split "gameir_test", run once.

Input = the 720p render upscaled 2x with Lanczos-3 in linear light (PIL float resize per channel), then 8-bit sRGB:
a spatial-upscaler stand-in made here (GameIR has no upscaler output). Reference = the 1440p render of the same sample.
Frames: up to 48 spread evenly over the sorted sample keys (scene/sequence/frame); families = scene (static_town05,
dynamic_town05). Tiles: three 512x512 per frame (x 192, 704, 1216; y 464) cut with 16 px margins; each tile's reference
is aligned by phase correlation and accepted with the fh6_data rule (shift <= 1 px, low-pass RMSE <= 6 codes).
At least 60 accepted tiles are required, otherwise the run is void."""
import io, tarfile
from pathlib import Path
import numpy as np, torch
from PIL import Image
from fh6_data import phase_shift, fourier_shift, _blur

TARS = {"gameir_test": Path(__file__).parent / "ext" / "gameir" / "GameIR-SR-test-000000.tar",
        "gameir_train": Path(__file__).parent / "ext" / "gameir_train" / "GameIR-SR-train-000000.tar"}  # train: mini train shard 0 (Town01-04), fresh validation for cycle PS
M, T, N_FRAMES, MIN_TILES = 16, 512, 48, 60
TILES = [(x, 464) for x in (192, 704, 1216)]


def _lin(s): return np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4)


def _srgb(l): return np.where(l <= 0.0031308, 12.92 * l, 1.055 * np.clip(l, 0, None) ** (1 / 2.4) - 0.055)


def upscale(rgb8):
    """Lanczos-3 x2 in linear light, rounded to 8-bit sRGB. rgb8: (H, W, 3) uint8 -> (3, 2H, 2W) float tensor."""
    lin = _lin(rgb8.astype(np.float64) / 255).astype(np.float32)
    h, w = lin.shape[:2]
    up = np.stack([np.asarray(Image.fromarray(lin[..., c], mode="F").resize((2 * w, 2 * h), Image.LANCZOS)) for c in range(3)], -1)
    out = np.round(255 * np.clip(_srgb(np.clip(up, 0, 1)), 0, 1)) / 255
    return torch.from_numpy(out.astype(np.float32)).permute(2, 0, 1)


def _members(split):
    tf = tarfile.open(TARS[split])
    rgb = {m.name: m for m in tf.getmembers() if m.isfile() and m.name.endswith(".rgb.png")}
    keys = {}
    for n in rgb:
        p = n.split("/")  # GameIR-SR/<scene>/<seq>/<res>/<frame>.rgb.png
        if len(p) == 5: keys.setdefault((p[1], p[2], p[4]), {})[p[3]] = rgb[n]
    return tf, {k: v for k, v in sorted(keys.items()) if "720p" in v and "1440p" in v}


def _read(tf, m): return np.asarray(Image.open(io.BytesIO(tf.extractfile(m).read())).convert("RGB"))


def load(split="gameir_test", info=None):
    tf, pairs = _members(split); keys = list(pairs)
    picks = sorted({int(round(i * (len(keys) - 1) / (N_FRAMES - 1))) for i in range(N_FRAMES)})
    fam = {}
    for i in picks:
        k = keys[i]; lo, hi = _read(tf, pairs[k]["720p"]), _read(tf, pairs[k]["1440p"])
        d = upscale(lo); r = torch.from_numpy(hi.astype(np.float32) / 255).permute(2, 0, 1)
        assert d.shape == r.shape == (3, 1440, 1920), (k, tuple(d.shape), tuple(r.shape))
        for x, y in TILES:
            td, tr = d[:, y - M:y + T + M, x - M:x + T + M], r[:, y - M:y + T + M, x - M:x + T + M]
            dy, dx = phase_shift(td, tr)
            tr = fourier_shift(tr, -dy, -dx).clamp(0, 1)
            lp = 255 * float((_blur(td[None]) - _blur(tr[None]))[..., M:-M, M:-M].square().mean().sqrt())
            ok = abs(dy) <= 1 and abs(dx) <= 1 and lp <= 6
            if info is not None: info.append({"scene": k[0], "seq": k[1], "frame": k[2], "tile": (x, y), "dy": dy, "dx": dx, "lowpass_rmse": lp, "accepted": ok})
            if ok: fam.setdefault(k[0], ([], []))[0].append(td[:, M:-M, M:-M]); fam[k[0]][1].append(tr[:, M:-M, M:-M])
    n = sum(len(v[0]) for v in fam.values())
    assert n >= MIN_TILES, f"void run: only {n} accepted tiles (< {MIN_TILES})"
    for scene, (ds, rs) in sorted(fam.items()): yield f"gameir/{scene}", torch.stack(ds), torch.stack(rs)


if __name__ == "__main__":  # acceptance report only (no method is evaluated): python gameir_data.py [split]
    import sys
    info = []
    for key, d, r in load(sys.argv[1] if len(sys.argv) > 1 else "gameir_test", info=info): print(key, tuple(d.shape))
    acc = [i for i in info if i["accepted"]]
    print(f"accepted {len(acc)}/{len(info)} tiles; low-pass RMSE median {np.median([i['lowpass_rmse'] for i in info]):.2f}, "
          f"|shift| max {max(max(abs(i['dy']), abs(i['dx'])) for i in info):.2f}")
    for s in sorted({i["scene"] for i in info}):
        v = [i for i in info if i["scene"] == s]; print(s, f"{sum(i['accepted'] for i in v)}/{len(v)}")
