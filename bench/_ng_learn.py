"""NG-E2: differentiable kernel optimization. The band high-pass inside P15's machinery is replaced by a D4-symmetric
7x7 DC-free kernel (9 orbit weights, initialised to P15's band blur) and trained to minimise LPIPS against the
reference at a fixed mid-band intensity (penalty on g_mid - target), on TRAIN = CGVQD dev + FH6 dev random crops.
Selection happens later on val with _ng_eval.py (set 'e2'). -> research/claude_ng_e2_kernel.json
Usage: python _ng_learn.py [target_g=1.2] [steps=300] [tag=e2]"""
import json, sys, random
import numpy as np, torch
import lpips
import candidate_ref as cr
from candidate_ref import Controls, spatial
import ng_proto as ng
from _p9_pareto import data, spec_power
from methods import luma


def frames():
    out = []
    with torch.inference_mode():
        for sp in ("dev", "fh6_dev"):
            for grp, x, r in data(sp):
                for k in range(x.shape[0]): out.append((x[k:k + 1].clone(), r[k:k + 1].clone()))
    return out


def main(target=1.2, steps=300, tag="e2", S=1.2, crop=384, batch=6, seed=0, rad=3):
    torch.manual_seed(seed); random.seed(seed)
    pairs = frames()
    net = lpips.LPIPS(net="alex", verbose=False).cuda().eval()
    for p in net.parameters(): p.requires_grad_(False)
    orbits = ng.d4_orbits(rad)
    w = torch.tensor([.06, .06, 0, .01, .01, 0, .01, 0, 0] if rad == 3 else [.06, .06, .01, .01, .01], device="cuda", requires_grad=True)
    opt = torch.optim.Adam([w], lr=2e-3)
    cr.BAND = ng.SHIP_BAND
    log = []
    for it in range(steps):
        xs, rs = [], []
        for _ in range(batch):
            x, r = random.choice(pairs)
            h, wd = x.shape[-2:]; i, j = random.randint(0, h - crop), random.randint(0, wd - crop)
            xs.append(x[..., i:i + crop, j:j + crop]); rs.append(r[..., i:i + crop, j:j + crop])
        x, r = torch.cat(xs), torch.cat(rs)
        cr.BAND_HP = lambda y: -(ng.orbit_features(y, orbits, rad) * w.view(1, -1, 1, 1)).sum(1, keepdim=True)
        y = spatial(x, Controls(strength=S), False)[:, :3]
        cr.BAND_HP = None
        lx, ly = luma(x)[:, 0], luma(y)[:, 0]
        g = (spec_power(ly, 0.10, 0.30) / spec_power(lx, 0.10, 0.30)).sqrt().mean()
        lp = net(2 * y - 1, 2 * r - 1).mean()
        loss = lp + 2.0 * (g - target).square()
        opt.zero_grad(); loss.backward(); opt.step()
        if it % 20 == 0 or it == steps - 1:
            log.append((it, float(lp.detach()), float(g.detach()), w.detach().cpu().tolist()))
            print(f"{it:4d} lpips {float(lp):.4f} g_mid {float(g):.3f} w {np.round(w.detach().cpu().numpy(), 4).tolist()}", flush=True)
    K = -ng.kernel_from(w.detach().cpu().numpy(), orbits, rad)  # band high-pass kernel (positive centre)
    json.dump({"target": target, "S": S, "r": rad, "seed": seed, "steps": steps, "w": w.detach().cpu().tolist(), "kernel": K.round(6).tolist(), "log": log},
              open(f"research/claude_ng_{tag}_kernel.json", "w"), indent=0)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(float(a[0]) if a else 1.2, int(a[1]) if len(a) > 1 else 300, a[2] if len(a) > 2 else "e2",
         seed=int(a[3]) if len(a) > 3 else 0, rad=int(a[4]) if len(a) > 4 else 3)
