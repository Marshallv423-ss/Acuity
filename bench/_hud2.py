import json, sys, torch
import indep_data
from hud_stress import hud
from exp_p4 import model
from restoration_metrics import ImageMetrics
from common import q8
cands = json.loads(sys.argv[1])
ids, truth, inputs = indep_data.datasets()
col, alpha = hud(len(truth))
comp = lambda x: q8(x * (1 - alpha) + col * alpha)
gt = comp(truth.cuda())
inside = (torch.nn.functional.max_pool2d(alpha, 5, 1, 2) > 0).float()
m = ImageMetrics("cuda", dists=False)
tot = {}
for fam, name, x in inputs:
    if fam not in ("sharp", "blur", "upscale"):
        continue
    xx = comp(x.cuda()); xn = x.cuda()
    row = []
    for i, o in enumerate(cands):
        fn = model(o)
        with torch.no_grad():
            out = q8(fn(xx)); ref = q8(fn(xn))
        lp = sum(m.score(out, gt)["lpips"]) / len(out)
        err = (out - gt).square().mean(1, keepdim=True)
        out_r = 1000 * ((err * (1 - inside)).sum() / (1 - inside).sum()).sqrt().item()
        # how much the HUD changed the restoration of the content outside it
        shift = 1000 * (((out - ref).square().mean(1, keepdim=True) * (1 - inside)).sum() / (1 - inside).sum()).sqrt().item()
        row.append(f"{lp:.4f}|{out_r:5.2f}|{shift:4.2f}")
        tot.setdefault(i, []).append(lp)
    print(f"{fam + '/' + name:20s}" + "  ".join(row), flush=True)
print("mean lpips", [round(sum(v) / len(v), 4) for v in tot.values()])
