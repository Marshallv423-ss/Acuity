"""Phase 4 (Claude): visual comparison sheets (after the P5 freeze). Native shaders on BSDS test images and CGVQD
frames; each sheet shows the same crop for reference, input, Acuity (P5 and fixed) and the common sharpeners,
3x nearest-neighbour magnified, with whole-image LPIPS / detail RMSE vs the reference.
Usage: python make_visuals_p5.py -> research/figures_p5/*.png"""
from pathlib import Path
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont
from benchmark_spatial import datasets
from native_baselines import Setting, batch
from restoration_metrics import ImageMetrics
from common import q8

OUT = Path("research/figures_p5")
METHODS = [("Acuity HQ", Setting("Acuity HQ", (0.8, 0.73, 0.0, 0.0))), ("Acuity HQ fixed", Setting("Acuity HQ fixed", (0.8, 0.73, 0.0, 0.0))),
           ("Acuity Lite", Setting("Acuity Lite", (0.8, 0.73, 0.0, 0.0))), ("RCAS 0.2", Setting("RCAS", (0.2, False))),
           ("AMD CAS 0", Setting("AMD CAS", (0.0,))), ("NIS 0.5", Setting("NIS", (0.5,))),
           ("LumaSharpen", Setting("LumaSharpen", (0.65, 0.035, 1, 1.0)))]
SCALE, CROP = 3, 96


def font():
    try:
        return ImageFont.truetype("arial.ttf", 15)
    except OSError:
        return ImageFont.load_default()


def tile(img, label, sub=""):
    a = (img.clamp(0, 1).permute(1, 2, 0).cpu().numpy() * 255 + 0.5).astype(np.uint8)
    im = Image.fromarray(a).resize((a.shape[1] * SCALE, a.shape[0] * SCALE), Image.NEAREST)
    canvas = Image.new("RGB", (im.width, im.height + 38), (24, 24, 24))
    canvas.paste(im, (0, 38))
    d = ImageDraw.Draw(canvas)
    d.text((4, 2), label, fill=(240, 240, 240), font=font())
    d.text((4, 19), sub, fill=(170, 200, 255), font=font())
    return canvas


def sheet(name, truth, source, y, x, metrics, crop=CROP):
    """truth, source: 1x3xHxW full images (methods see the whole image; only the crop is shown)."""
    outs = {"Reference": truth, "Input": source}
    for label, spec in METHODS:
        outs[label] = q8(batch(spec, source).to(source.device)[:, :3])
    tiles = []
    for label, img in outs.items():
        c = img[0, :, y:y + crop, x:x + crop]
        sub = ""
        if label != "Reference":  # whole-image scores
            s = metrics.score(img[:, :3], truth[:, :3])
            sub = f"LPIPS {float(s['lpips'][0]):.3f}  dRMSE {float(s['detail_rmse'][0]):.1f}"
        tiles.append(tile(c, label, sub))
    cols = 3
    rows = (len(tiles) + cols - 1) // cols
    W, H = tiles[0].width, tiles[0].height
    full = Image.new("RGB", (cols * W + (cols - 1) * 4, rows * H + (rows - 1) * 4), (0, 0, 0))
    for i, t in enumerate(tiles):
        full.paste(t, ((i % cols) * (W + 4), (i // cols) * (H + 4)))
    OUT.mkdir(parents=True, exist_ok=True)
    full.save(OUT / f"{name}.png")
    print("wrote", OUT / f"{name}.png", flush=True)


@torch.inference_mode()
def main():
    metrics = ImageMetrics("cuda", dists=False)
    ids, truth, inputs = datasets("test", 8)
    truth = truth.cuda()
    pick = {"blur/moderate": 1, "blur/taa": 2, "upscale/bicubic58": 3, "upscale/lanczos75": 4, "noise/grain": 5, "sharp/native": 6}
    for fam, name, x in inputs:
        key = f"{fam}/{name}"
        if key in pick:
            i = pick[key]
            g = truth[i:i + 1, :3]
            # crop with the most reference detail
            hp = (g - torch.nn.functional.avg_pool2d(g, 5, 1, 2)).abs().mean(1, keepdim=True)
            score = torch.nn.functional.avg_pool2d(hp, CROP, 8)
            yy, xx = divmod(int(score.flatten().argmax()), score.shape[-1])
            sheet(f"bsds_test_{fam}_{name}", g, x[i:i + 1, :3].cuda(), yy * 8, xx * 8, metrics)
    from benchmark_rendered import CGVQD, material, frames, clip_metadata
    rows = [r for r in material() if r["distortion_type"] == "xess_input_scale" and r["distortion_label"] in ("2", "1.5", "3")]
    for r in rows:
        dist, ref = CGVQD / "vids" / r["dist_vid_path"], CGVQD / "vids" / r["ref_vid_path"]
        w, h, n, _ = clip_metadata(dist)
        src, gt = frames(dist, [n // 2], min(w, h)), frames(ref, [n // 2], min(w, h))
        hp = (gt - torch.nn.functional.avg_pool2d(gt, 5, 1, 2)).abs().mean(1, keepdim=True)
        score = torch.nn.functional.avg_pool2d(hp, 128, 16)
        yy, xx = divmod(int(score.flatten().argmax()), score.shape[-1])
        sheet(f"cgvqd_xess{r['distortion_label']}x_{r['scene_name']}", gt, src, yy * 16, xx * 16, metrics, crop=128)


if __name__ == "__main__":
    main()
