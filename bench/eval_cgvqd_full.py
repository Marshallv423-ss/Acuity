"""Phase 4 (Claude): full-frame (1024x1024) CGVQD rendered pairs. Unlike benchmark_rendered.py (384 px centre crops),
whole frames give Acuity's 64 px regional statistics realistic support. Native shaders; Acuity drawn image by image.
Held-out real-rendered check, run once after the P5 freeze. Usage: python eval_cgvqd_full.py [frames per clip]"""
import json, sys
from pathlib import Path
import torch
from benchmark_rendered import CGVQD, material, frames, clip_metadata
from native_baselines import Setting, batch
from restoration_metrics import ImageMetrics
from common import q8

METHODS = [Setting("Input"), Setting("Acuity HQ", (0.8, 0.73, 0.0, 0.0)), Setting("Acuity Fast", (0.8, 0.73, 0.0, 0.0)),
           Setting("Acuity Lite", (0.8, 0.73, 0.0, 0.0)), Setting("Acuity HQ fixed", (0.8, 0.73, 0.0, 0.0)),
           Setting("Acuity Lite fixed", (0.8, 0.73, 0.0, 0.0)), Setting("RCAS", (0.2, False)), Setting("RCAS", (1.0, True)),
           Setting("AMD CAS", (0.0,)), Setting("ReShade CAS", (0.0, 1.0)), Setting("NIS", (0.5,)),
           Setting("LumaSharpen", (0.65, 0.035, 1, 1.0))]
KEYS = ("lpips", "psnr", "detail_rmse", "low_detail_rmse", "texture_db", "gradient_rmse", "out_of_range")


@torch.inference_mode()
def main(per_clip=4):
    rows = material()
    metrics = ImageMetrics("cuda", dists=False)
    report = {}
    for row in rows:
        dist, ref = CGVQD / "vids" / row["dist_vid_path"], CGVQD / "vids" / row["ref_vid_path"]
        w, h, n, _ = clip_metadata(dist)
        size = min(w, h)
        picks = sorted({int(round(i * (n - 1) / (per_clip - 1))) for i in range(per_clip)})
        src, truth = frames(dist, picks, size), frames(ref, picks, size)
        key = f"{row['distortion_type']}/{row['scene_name']}/{row['distortion_label']}"
        out = {}
        for spec in METHODS:
            restored = q8(batch(spec, src).to(src.device)[:, :3])
            scores = metrics.score(restored, truth)
            out[spec.name] = {k: float(torch.as_tensor(scores[k]).float().mean()) for k in KEYS}
        report[key] = out
        print(key, " ".join(f"{m.split()[0][:6]}{'-' + m.split()[1][:4] if len(m.split()) > 1 else ''} {v['lpips']:.4f}"
                             for m, v in out.items()), flush=True)
    Path("research/claude_cgvqd_full.json").write_text(json.dumps(report, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
