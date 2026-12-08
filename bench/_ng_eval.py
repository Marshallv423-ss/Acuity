"""NG evaluation: every candidate x strength on a split, metrics stored per clip (the independent unit) so matched-
intensity comparisons can carry paired clip-level bootstrap intervals (_ng_matched.py).
Intensity measures: g_mid (0.10-0.30 c/px luma amplitude gain), g_hf (0.40-0.50), g_grad (gradient RMS gain).
Fidelity: LPIPS, detail RMSE, PSNR, gradient RMSE; artefacts: oor (overshoot outside the 3x3 range), change RMS.
Usage: python _ng_eval.py <split> <out.json> <candidate-set> [name prefixes...]"""
import json, sys, time
import torch
from _p9_pareto import data, spec_power
from restoration_metrics import ImageMetrics
from methods import luma
from common import q8
import ng_sets


def grad_rms(l):
    gx = l[..., :, 2:] - l[..., :, :-2]; gy = l[..., 2:, :] - l[..., :-2, :]
    return (gx[..., 1:-1, :].square() + gy[..., :, 1:-1].square()).mean((-2, -1)).sqrt()


@torch.inference_mode()
def main(split, out, cset, names=None):
    import os
    use_dists = os.environ.get("NG_DISTS") == "1"  # framework v2 (P17_RESEARCH.md): DISTS as a second perceptual metric
    global CHUNK
    CHUNK = int(os.environ.get("NG_CHUNK", "0"))
    m = ImageMetrics("cuda", dists=use_dists)
    cands = ng_sets.SETS[cset]()
    if names: cands = {k: v for k, v in cands.items() if any(k.startswith(n) for n in names)}
    rows = {}
    t0 = time.time()
    for i, (grp, x, ref) in enumerate(data(split)):
        item = f"{grp}#{i}"
        lx = luma(x)[:, 0]
        pin_mid, pin_hf, pin_g = spec_power(lx, 0.10, 0.30), spec_power(lx, 0.40, 0.50), grad_rms(lx)
        for name, fn in cands.items():
            if CHUNK and x.shape[0] > CHUNK:  # NG_CHUNK: same per-tile results, bounded GPU memory (large tiles + DISTS)
                y = torch.cat([q8(fn(x[j:j + CHUNK])[:, :3].clamp(0, 1)) for j in range(0, x.shape[0], CHUNK)])
                parts = [m.score(y[j:j + CHUNK], ref[j:j + CHUNK]) for j in range(0, x.shape[0], CHUNK)]
                s = {k: torch.cat([torch.as_tensor(p[k]).reshape(-1) for p in parts]) for k in parts[0]}
            else:
                y = q8(fn(x)[:, :3].clamp(0, 1)); s = m.score(y, ref)
            ly = luma(y)[:, 0]
            r = {k: float(torch.as_tensor(s[k]).float().mean()) for k in ("lpips", "psnr", "detail_rmse", "gradient_rmse", "texture_db", "low_detail_rmse")}
            if use_dists: r["dists"] = float(torch.as_tensor(s["dists"]).float().mean())
            r["g_mid"] = float((spec_power(ly, 0.10, 0.30) / pin_mid).sqrt().mean())
            r["g_hf"] = float((spec_power(ly, 0.40, 0.50) / pin_hf).sqrt().mean())
            r["g_grad"] = float((grad_rms(ly) / pin_g).mean())
            r["oor"] = float(torch.as_tensor(s["out_of_range"]).float().mean())
            r["change_rms"] = float(1000 * (ly - lx).square().mean().sqrt())
            rows.setdefault(grp, {}).setdefault(item, {})[name] = r
        print(f"{item} done {time.time() - t0:.0f}s", flush=True)
    json.dump(rows, open(out, "w"), indent=0)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:] or None)
