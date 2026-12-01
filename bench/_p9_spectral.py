"""Phase 9, Q1: how much of the reference detail is linearly recoverable from real upscaler output?
Per radial band (cycles/px): amplitude ratio ref/input, coherence, Wiener-optimal gain, and the effective gain and
coherence of Acuity HQ P8 output. Plus oracle isotropic-linear-filter PSNR. -> research/claude_p9_spectral.json"""
import json, math, torch
from benchmark_rendered import CGVQD, material, frames, clip_metadata
from native_baselines import Setting, batch
from common import q8
from methods import luma
EDGES = torch.tensor([0, .04, .08, .12, .16, .20, .24, .28, .32, .36, .40, .45, .5, .71])
def spec(y):
    y = y - y.mean(dim=(-2, -1), keepdim=True)
    h, w = y.shape[-2:]
    win = torch.hann_window(h, device=y.device)[:, None] * torch.hann_window(w, device=y.device)[None]
    return torch.fft.fft2(y * win)
@torch.inference_mode()
def main(per_clip=4):
    out = {}
    for row in material():
        dist, ref = CGVQD / "vids" / row["dist_vid_path"], CGVQD / "vids" / row["ref_vid_path"]
        w, h, n, _ = clip_metadata(dist); size = min(w, h)
        picks = sorted({int(round(i * (n - 1) / (per_clip - 1))) for i in range(per_clip)})
        src, truth = frames(dist, picks, size), frames(ref, picks, size)
        acu = q8(batch(Setting("Acuity HQ", (0.8, 0.73, 0.0, 0.0)), src).to(src.device)[:, :3])
        X, Y, A = (spec(luma(t)[:, 0]) for t in (src, truth, acu))
        fy = torch.fft.fftfreq(X.shape[-2], device=X.device)[:, None]; fx = torch.fft.fftfreq(X.shape[-1], device=X.device)[None]
        r = (fx ** 2 + fy ** 2).sqrt()
        bands = []
        mse_in = mse_opt = 0.0
        for lo, hi in zip(EDGES[:-1].tolist(), EDGES[1:].tolist()):
            m = (r >= lo) & (r < hi)
            px = (X.abs() ** 2)[:, m].sum(); py = (Y.abs() ** 2)[:, m].sum(); pa = (A.abs() ** 2)[:, m].sum()
            cxy = (X.conj() * Y)[:, m].sum(); cay = (A.conj() * Y)[:, m].sum(); cxa = (X.conj() * A)[:, m].sum()
            bands.append({"band": [lo, hi], "amp_ref_over_in": float((py / px).sqrt()), "coherence": float(cxy.abs() ** 2 / (px * py)),
                          "wiener_gain": float(cxy.real / px), "acuity_gain": float(cxa.real / px),
                          "acuity_coherence": float(cay.abs() ** 2 / (pa * py)),
                          "err_in": float((px + py - 2 * cxy.real) / py), "err_wiener": float((py - cxy.real ** 2 / px) / py),
                          "err_acuity": float((pa + py - 2 * cay.real) / py)})
        out[f"{row['distortion_type']}/{row['scene_name']}/{row['distortion_label']}"] = bands
        print(list(out)[-1], flush=True)
    json.dump(out, open("research/claude_p9_spectral.json", "w"), indent=1)
    for grp in ("xess", "nppd", "alsarr"):
        ks = [k for k in out if k.startswith(grp)]
        print("==", grp, len(ks))
        print("band       amp_r  coher  wienerG acuityG acuCoh errIn  errW   errAcu")
        for i in range(len(EDGES) - 1):
            v = {q: sum(out[k][i][q] for k in ks) / len(ks) for q in out[ks[0]][i] if q != "band"}
            print(f"{EDGES[i]:.2f}-{EDGES[i+1]:.2f} " + " ".join(f"{v[q]:6.3f}" for q in ("amp_ref_over_in", "coherence", "wiener_gain", "acuity_gain", "acuity_coherence", "err_in", "err_wiener", "err_acuity")))
if __name__ == "__main__":
    main()
