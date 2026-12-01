"""Constant regional multiplier sweep on CGVQD XeSS full frames (mirror HQ, P5 noise floor) vs native reference."""
import json, torch
from benchmark_rendered import CGVQD, material, frames, clip_metadata
from exp_p4 import model
from restoration_metrics import ImageMetrics
from common import q8
P5 = {"rsmooth": 1, "rmed": True, "valid": 1e-4, "noise": [1, "min"]}
GRID = (0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0)
met = ImageMetrics("cuda", dists=False)
rows = [r for r in material() if r["distortion_type"] == "xess_input_scale"]
out = {}
with torch.no_grad():
    for r in rows:
        dist, ref = CGVQD / "vids" / r["dist_vid_path"], CGVQD / "vids" / r["ref_vid_path"]
        w, h, n, _ = clip_metadata(dist); picks = [n // 4, n // 2, 3 * n // 4]
        src, gt = frames(dist, picks, min(w, h)).cuda(), frames(ref, picks, min(w, h)).cuda()
        key = f"{r['scene_name']}/{r['distortion_label']}"
        out[key] = {}
        for m in GRID:
            y = src[:, :3] if m == 0 else q8(model({**P5, "lo": m, "hi": m})(src[:, :3]))
            s = met.score(y, gt[:, :3])
            out[key][m] = {k: float(torch.as_tensor(s[k]).mean()) for k in ("lpips", "detail_rmse", "low_detail_rmse", "texture_db")}
        print(key, " ".join(f"{m}:{out[key][m]['lpips']:.4f}/{out[key][m]['detail_rmse']:.1f}" for m in GRID), flush=True)
json.dump(out, open("research/claude_cgvqd_msweep.json", "w"), indent=1)
import numpy as np
print("mean", " ".join(f"{m}:{np.mean([v[m]['lpips'] for v in out.values()]):.4f}/{np.mean([v[m]['detail_rmse'] for v in out.values()]):.2f}/{np.mean([v[m]['texture_db'] for v in out.values()]):+.2f}" for m in GRID))
