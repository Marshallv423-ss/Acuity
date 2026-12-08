"""P17j vs its mirror (CB j5) on real 8-bit frames from the v2 cache (qrisp_train, arm_nss, fh6_dev, gameir_test inputs;
first 3 tiles each), Strength 0.8 / 1.6 / 2.4. Reports max |diff| (codes), mean, and the share of pixels differing by
> 0.5 and > 1 code. usage: python _p17j_realframes.py AcuityP17j.fx out.json"""
import json, sys
from pathlib import Path
import torch
import candidate_gpu as cg
from candidate_ref import Controls
import _p17j_parity as pj

cg.CANDIDATE = Path(sys.argv[1]).resolve()
rows = []
for name in ("qrisp_train", "arm_nss", "fh6_dev", "gameir_test"):
    for k, (_, x, _) in enumerate(torch.load(Path(__file__).parent / "ext" / "v2_cache" / f"{name}.pt")[:3]):
        x = x[:1, :3].float().cuda()
        image = torch.cat((x, torch.ones_like(x[:, :1])), 1)
        for S in (0.8, 1.6, 2.4):
            params = Controls(strength=S)
            g = cg.draw_sequence(image, [(params, 1, 16.7)], False, 1)
            m = pj.mirror(image, params, False, 1, True)
            d = (g - m)[:, :3].abs() * 255
            rows.append({"set": name, "tile": k, "S": S, "shape": list(x.shape), "max": d.max().item(), "mean": d.mean().item(),
                         "frac_gt_half": float((d > 0.5).float().mean()), "frac_gt_1": float((d > 1).float().mean())})
            r = rows[-1]
            print(f"{name:12s} #{k} S{S}: max {r['max']:.3f} mean {r['mean']:.5f} >0.5: {100 * r['frac_gt_half']:.4f}% >1: {100 * r['frac_gt_1']:.4f}%", flush=True)
json.dump(rows, open(sys.argv[2], "w"), indent=1)
print("overall max", max(r["max"] for r in rows), "mean share >0.5 code", sum(r["frac_gt_half"] for r in rows) / len(rows))
