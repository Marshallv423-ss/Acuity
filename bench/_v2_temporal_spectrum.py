"""Diagnosis (no method scored): at which spatial frequencies does TAAU temporal error live, relative to image content?
QRISP training scenes (same picks as _v2_temporal.py, 3 segments per scene), frames 22-29. Per radial band (0.05-wide,
c/px): power of the input temporal error e = f(t) - warp(f(t-1)) (masked pixels zeroed, Hann window) vs power of the
frame itself, and of the reference-minus-input difference (the energy sharpening should restore).
Output: research/claude_v2_temporal_spectrum.json
usage: python _v2_temporal_spectrum.py"""
import json
from pathlib import Path
import numpy as np, torch
import qrisp_train_data as qt
from qrisp_train_data import SPLITS, LAST, _png, _paths
from _p17m3_engine_mv import taau_frames, sample, DEV
from _v2_temporal import grid, FIRST, TOL
from methods import luma
from fh6_data import phase_shift, fourier_shift

BANDS = np.arange(0.0, 0.55, 0.05)


def radial(img):
    h, w = img.shape[-2:]
    win = torch.hann_window(h, device=img.device)[:, None] * torch.hann_window(w, device=img.device)[None]
    P = torch.fft.fft2((img - img.mean()) * win).abs() ** 2
    fy = torch.fft.fftfreq(h, device=img.device)[:, None]; fx = torch.fft.fftfreq(w, device=img.device)[None]
    r = (fx ** 2 + fy ** 2).sqrt()
    return [float(P[(r >= a) & (r < a + 0.05)].mean()) for a in BANDS[:-1]]


@torch.inference_mode()
def main():
    acc = {"err": [], "sig": [], "missing": []}
    for split in ("qrisp_train", "qrisp_train2"):
        scenes, calf = SPLITS[split]
        cal = json.load(open(Path(__file__).parent / "research" / calf))
        dup = qt.duplicates(split) if split != "qrisp_train" else {}
        for scene in scenes:
            segs = [g for g in qt.segments(scene) if g not in dup.get(scene, {})]
            for seg in sorted({segs[int(round(i * (len(segs) - 1) / 2))] for i in range(3)}):
                fr = taau_frames(scene, seg, cal[scene], LAST - FIRST + 1); ts = sorted(fr)
                H, W = fr[LAST].shape[-2:]
                c = (slice(28, H - 28), slice(32, W - 32))
                e_sp, s_sp = [], []
                for t in ts[1:]:
                    X, Y, ok = grid(scene, seg, t, cal[scene], H, W)
                    d = luma((fr[t] - sample(fr[t - 1], X, Y))[None])[0, 0]
                    d = torch.where(ok & (d.abs() < TOL), d, torch.zeros_like(d))
                    e_sp.append(radial(d[c])); s_sp.append(radial(luma(fr[t][None])[0, 0][c]))
                ref = _png(_paths(scene, seg, LAST)["ref"]).to(DEV)
                x = fr[LAST]; dy, dx = phase_shift(x.cpu(), ref.cpu()); ref = fourier_shift(ref.cpu(), -dy, -dx).to(DEV)
                acc["missing"].append(radial((luma(ref[None]) - luma(x[None]))[0, 0][c]))
                acc["err"].append(np.mean(e_sp, 0)); acc["sig"].append(np.mean(s_sp, 0))
                print(scene, seg, flush=True)
    out = {"bands": [f"{a:.2f}-{a + 0.05:.2f}" for a in BANDS[:-1]]}
    for k, v in acc.items(): out[k] = np.mean(np.log10(np.array(v) + 1e-20), 0).tolist()  # mean log10 power
    out["err_over_sig_db"] = (10 * (np.array(out["err"]) - np.array(out["sig"]))).tolist()
    out["err_over_missing_db"] = (10 * (np.array(out["err"]) - np.array(out["missing"]))).tolist()
    for i, b in enumerate(out["bands"]): print(b, f"err/sig {out['err_over_sig_db'][i]:+.1f} dB  err/missing {out['err_over_missing_db'][i]:+.1f} dB")
    json.dump(out, open(Path(__file__).parent / "research" / "claude_v2_temporal_spectrum.json", "w"), indent=1)


if __name__ == "__main__":
    main()
