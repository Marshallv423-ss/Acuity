"""Phase 9, Q1b: are CGVQD dist/ref frames pixel-aligned? Sub-pixel phase-correlation shift per frame.
If misaligned, recompute coherence after aligning (Fourier shift). -> research/claude_p9_align.json"""
import json, torch
from benchmark_rendered import CGVQD, material, frames, clip_metadata
from methods import luma
from _p9_spectral import spec, EDGES
def shift_est(X, Y):
    R = X.conj() * Y; R = R / (R.abs() + 1e-12)
    c = torch.fft.ifft2(R).real
    h, w = c.shape[-2:]
    i = int(c.flatten().argmax()); y0, x0 = divmod(i, w)
    def sub(a, b, d):
        return 0.5 * (a - b) / (a - 2 * d + b) if (a - 2 * d + b) != 0 else 0.0
    dy = sub(float(c[(y0 - 1) % h, x0]), float(c[(y0 + 1) % h, x0]), float(c[y0, x0]))
    dx = sub(float(c[y0, (x0 - 1) % w]), float(c[y0, (x0 + 1) % w]), float(c[y0, x0]))
    sy = (y0 if y0 <= h // 2 else y0 - h) - dy; sx = (x0 if x0 <= w // 2 else x0 - w) - dx
    return sy, sx, float(c.max())
@torch.inference_mode()
def main(per_clip=4):
    out = {}
    for row in material():
        dist, ref = CGVQD / "vids" / row["dist_vid_path"], CGVQD / "vids" / row["ref_vid_path"]
        w, h, n, _ = clip_metadata(dist); size = min(w, h)
        picks = sorted({int(round(i * (n - 1) / (per_clip - 1))) for i in range(per_clip)})
        src, truth = frames(dist, picks, size), frames(ref, picks, size)
        X, Y = spec(luma(src)[:, 0]), spec(luma(truth)[:, 0])
        key = f"{row['distortion_type']}/{row['scene_name']}/{row['distortion_label']}"
        out[key] = [shift_est(X[i], Y[i]) for i in range(X.shape[0])]
        print(key, [(round(a, 2), round(b, 2), round(p, 3)) for a, b, p in out[key]], flush=True)
    json.dump(out, open("research/claude_p9_align.json", "w"), indent=1)
if __name__ == "__main__":
    main()
