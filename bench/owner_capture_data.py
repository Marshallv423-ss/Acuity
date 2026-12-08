"""Owner game captures (paired upscaler output vs native reference of the same frame), pre-registered in
research/P17_RESEARCH.md ("Owner captures") before any capture exists. Local only: bench/ext/owner_captures/ (ignored).

File names: <Game>_loc<NN>_<mode>.png. mode "native" is the reference (native DLAA/TAA or downsampled DSR/4K render);
every other mode (e.g. dlssQ, dlssP, fsrQ, xessQ) is an input of the same frame, same output resolution, lossless PNG.
Split (fixed now): per game, locations sorted by number; positions 0, 2, 4, ... -> cap_dev, 1, 3, 5, ... -> cap_test.
cap_test is run once per frozen candidate. Families = game x mode; groups = game.
Tiles: a 3 x 2 grid of 512 x 512 tiles (16 px margins) centred in the frame; acceptance as fh6_data (phase-correlation
shift <= 1 px after alignment of the reference onto the input, Gaussian(2) low-pass RMSE <= 6 codes)."""
import re, sys
from pathlib import Path
import numpy as np, torch
from PIL import Image
from fh6_data import phase_shift, fourier_shift, _blur

ROOT = Path(__file__).parent / "ext" / "owner_captures"
M, T = 16, 512
PAT = re.compile(r"^(?P<game>.+?)_loc(?P<loc>\d+)_(?P<mode>[A-Za-z0-9]+)\.png$", re.I)


def _png(p): return torch.from_numpy(np.asarray(Image.open(p).convert("RGB"), np.float32) / 255).permute(2, 0, 1)


def index():
    """{game: {loc: {mode: path}}} for locations that have a native reference and at least one input."""
    out = {}
    for p in sorted(ROOT.rglob("*.png")):
        m = PAT.match(p.name)
        if m: out.setdefault(m["game"], {}).setdefault(int(m["loc"]), {})[m["mode"].lower()] = p
    return {g: {l: v for l, v in ls.items() if "native" in v and len(v) > 1} for g, ls in out.items()}


def split_locs(locs, split):
    s = sorted(locs); return [l for i, l in enumerate(s) if i % 2 == (0 if split == "cap_dev" else 1)]


def tiles_of(h, w):
    ys = [h // 2 - (T + 2 * M), h // 2] if h >= 2 * (T + 2 * M) else [(h - T - 2 * M) // 2]
    x0 = (w - 3 * (T + 2 * M)) // 2
    xs = [x0 + i * (T + 2 * M) for i in range(3)] if x0 >= 0 else [(w - T - 2 * M) // 2]
    return [(x, y) for y in ys for x in xs]


def load(split, info=None):
    for game, locs in index().items():
        fam = {}
        for loc in split_locs(locs, split):
            ref = _png(locs[loc]["native"])
            for mode, p in locs[loc].items():
                if mode == "native": continue
                d = _png(p)
                if d.shape != ref.shape:
                    if info is not None: info.append({"game": game, "loc": loc, "mode": mode, "error": "size mismatch"})
                    continue
                for x, y in tiles_of(*d.shape[-2:]):
                    td, tr = d[:, y:y + T + 2 * M, x:x + T + 2 * M], ref[:, y:y + T + 2 * M, x:x + T + 2 * M]
                    dy, dx = phase_shift(td, tr); tr = fourier_shift(tr, -dy, -dx).clamp(0, 1)
                    lp = 255 * float((_blur(td[None]) - _blur(tr[None]))[..., M:-M, M:-M].square().mean().sqrt())
                    ok = abs(dy) <= 1 and abs(dx) <= 1 and lp <= 6
                    if info is not None: info.append({"game": game, "loc": loc, "mode": mode, "tile": (x, y), "dy": dy, "dx": dx, "lowpass_rmse": lp, "accepted": ok})
                    if ok: fam.setdefault(mode, ([], []))[0].append(td[:, M:-M, M:-M]); fam[mode][1].append(tr[:, M:-M, M:-M])
        for mode, (ds, rs) in fam.items():
            yield f"{split}/{game}_{mode}", torch.stack(ds), torch.stack(rs)


if __name__ == "__main__":  # python owner_capture_data.py : inventory + acceptance report (no method)
    idx = index()
    for g, ls in idx.items(): print(g, "locations", len(ls), "dev", split_locs(ls, "cap_dev"), "test", split_locs(ls, "cap_test"), "modes", sorted({m for v in ls.values() for m in v}))
    for split in ("cap_dev", "cap_test"):
        info = []
        for key, d, r in load(split, info): print(key, tuple(d.shape))
        print(split, "accepted", sum(i.get("accepted", False) for i in info), "/", len(info))
