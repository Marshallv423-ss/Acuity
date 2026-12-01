"""Score preservation-matched Acuity settings (chosen on BSDS validation) on the same CGVQD frames as claude_test_rendered.json."""
import json
from pathlib import Path
import numpy as np, torch
import benchmark_rendered as B
from common import DEV, q8
from native_baselines import Setting, batch
from restoration_metrics import ImageMetrics

specs = {"Acuity HQ 0.4": Setting("Acuity HQ", (0.4, 0.73, 0.0, 0.0)), "Acuity Lite 0.5": Setting("Acuity Lite", (0.5, 0.73, 0.0, 0.0))}
prior = json.load(open("research/claude_test_rendered.json"))
metrics = ImageMetrics(DEV)
out = {}
with torch.inference_mode():
    for row in B.material():
        name = row["dist_vid_path"]
        r = prior.get(name)
        if not r or "scores" not in r:
            continue
        a, b = (B.CGVQD / "vids" / row[k] for k in ("dist_vid_path", "ref_vid_path"))
        source, truth = B.frames(a, r["frames"], r["crop"]), B.frames(b, r["frames"], r["crop"])
        out[name] = {"category": r["category"], "scores": {m: metrics.score(q8(batch(s, source)), truth) for m, s in specs.items()}}
Path("research/claude_test_rendered_matched.json").write_text(json.dumps(out, indent=1))
cats = {}
for name, r in out.items():
    for m, sc in {**prior[name]["scores"], **r["scores"]}.items():
        cats.setdefault(r["category"], {}).setdefault(m, []).append(np.mean(sc["lpips"]))
for cat, ms in cats.items():
    print(cat, {m: round(float(np.mean(v)), 4) for m, v in sorted(ms.items(), key=lambda kv: np.mean(kv[1]))})
