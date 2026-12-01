"""H6 controls: (a) uniform relaxation with the same mean scale as the oracle cue; (b) already-sharp input (truth frames
as input, cue from the truth sequence). HQ only. -> research/claude_h6_controls.json"""
import json, torch
import candidate_ref as cr
from candidate_ref import Controls, spatial
from common import q8
from temporal_data import make_sequence
from restoration_metrics import ImageMetrics
from _h6 import cue
metrics = ImageMetrics("cuda", dists=False)
out = {}
for name in ("pan_slow", "jitter", "render_noise", "thin_geometry", "foliage"):
    seq = make_sequence(name, "val", 60, count=3, size=192)
    res = {}
    for label, sharp in (("blurred", False), ("sharp", True)):
        frames = seq.truth if sharp else seq.frames
        for mode, g in (("none", 0.0), ("cue", 0.6), ("uniform", 0.6), ("cue", 1.0), ("uniform", 1.0)):
            rows = []
            for t in range(1, len(frames)):
                c = cue(frames[t], frames[t - 1], seq.warp_previous[t]) * seq.valid[t].float()
                cr.PROT_MAP = None if mode == "none" else (1 - g * c) if mode == "cue" else (1 - g * c.mean()) * torch.ones_like(c)
                try:
                    o = q8(spatial(frames[t], Controls(), False))
                finally:
                    cr.PROT_MAP = None
                sc = metrics.score(o, seq.truth[t])
                rows.append([float(torch.as_tensor(sc[k]).float().mean()) for k in ("lpips", "detail_rmse")])
            res[f"{label} {mode} g{g}"] = [sum(r[i] for r in rows) / len(rows) for i in range(2)]
    out[name] = res
    print("==", name)
    for k, (l, d) in res.items():
        print(f"   {k:22s} lpips {l:.4f} detail {d:6.2f}")
json.dump(out, open("research/claude_h6_controls.json", "w"), indent=1)
