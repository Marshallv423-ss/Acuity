"""L1 (new class: learned NON-linear band term; NG1 learned only a linear kernel): inside P16's machinery (gate, noise
support, Nyquist protection, limiter unchanged) the band term becomes band(y) + net(band(y)), net = conv3x3(1->8) ->
ReLU -> conv3x3(8->1) (153 weights, 5x5 receptive field on the band map, shader-feasible). The last layer starts at
zero, so training starts exactly at P16. Loss as NG1 (_ng_learn.py): LPIPS(alex) vs reference + 2 (g_mid - target)^2 at
Strength 1.2, target 1.2, random 384^2 crops.
Overfitting control: two folds over whole data sets; each model is evaluated only on the sets it never saw (set 'l1',
env L1_MODEL). Fold A trains on dev, fh6_dev, qrisp_test, bsds_val; fold B on val, arm_nss, splat_dev, srgd_test.
usage: python _p17l_learn.py <A|B> [steps=400] [seed=0] -> research/claude_p17l_l1_<fold>.pt/.json"""
import json, sys, random
import numpy as np, torch, torch.nn as nn
import lpips
import candidate_ref as cr
from candidate_ref import Controls, spatial
import ng_proto as ng
from _p9_pareto import data, spec_power
from methods import luma

FOLDS = {"A": ("dev", "fh6_dev", "qrisp_test", "bsds_val"), "B": ("val", "arm_nss", "splat_dev", "srgd_test")}


class Net(nn.Module):
    def __init__(self, ch=8):
        super().__init__()
        self.a = nn.Conv2d(1, ch, 3, padding=1, padding_mode="replicate")
        self.b = nn.Conv2d(ch, 1, 3, padding=1, padding_mode="replicate")
        nn.init.zeros_(self.b.weight); nn.init.zeros_(self.b.bias)
        with torch.no_grad(): self.a.weight.mul_(10.0)  # band values are ~0.01-0.05: bring them to the ReLU's scale

    def forward(self, b): return self.b(torch.relu(self.a(b))) * 0.1


def hp_of(net):
    return lambda y: (lambda b: b + net(b))(cr.band_highpass(y, ng.SHIP_BAND[2]))


def frames(splits):
    out = []
    with torch.inference_mode():
        for sp in splits:
            for grp, x, r in data(sp):
                for k in range(x.shape[0]): out.append((x[k:k + 1, :3].cpu().clone(), r[k:k + 1, :3].cpu().clone(), sp))
    return out


def main(fold, steps=400, seed=0, S=1.2, target=1.2, crop=384, batch=6):
    torch.manual_seed(seed); random.seed(seed)
    pairs = frames(FOLDS[fold]); by = {}
    for p in pairs: by.setdefault(p[2], []).append(p)
    lp_net = lpips.LPIPS(net="alex", verbose=False).cuda().eval()
    for p in lp_net.parameters(): p.requires_grad_(False)
    net = Net().cuda(); opt = torch.optim.Adam(net.parameters(), lr=1e-3)
    cr.BAND = ng.SHIP_BAND; log = []
    for it in range(steps):
        xs, rs = [], []
        for _ in range(batch):
            x, r, _sp = random.choice(by[random.choice(list(by))])  # sets weighted equally
            h, wd = x.shape[-2:]; c = min(crop, h, wd); i, j = random.randint(0, h - c), random.randint(0, wd - c)
            xs.append(x[..., i:i + c, j:j + c][..., :min(crop, h), :min(crop, wd)]); rs.append(r[..., i:i + c, j:j + c])
        c = min(t.shape[-1] for t in xs); c2 = min(t.shape[-2] for t in xs)
        x = torch.cat([t[..., :c2, :c] for t in xs]).cuda(); r = torch.cat([t[..., :c2, :c] for t in rs]).cuda()
        cr.BAND_HP = hp_of(net)
        y = spatial(x, Controls(strength=S), False)[:, :3]
        cr.BAND_HP = None
        g = (spec_power(luma(y)[:, 0], .1, .3) / spec_power(luma(x)[:, 0], .1, .3)).sqrt().mean()
        lp = lp_net(2 * y - 1, 2 * r - 1).mean()
        loss = lp + 2.0 * (g - target).square()
        opt.zero_grad(); loss.backward(); opt.step()
        if it % 25 == 0 or it == steps - 1:
            log.append((it, float(lp), float(g))); print(f"{fold} {it:4d} lpips {float(lp):.4f} g_mid {float(g):.3f}", flush=True)
    torch.save(net.state_dict(), f"research/claude_p17l_l1_{fold}.pt")
    json.dump({"fold": fold, "train_sets": FOLDS[fold], "steps": steps, "seed": seed, "S": S, "target": target, "log": log},
              open(f"research/claude_p17l_l1_{fold}.json", "w"), indent=0)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], int(a[1]) if len(a) > 1 else 400, int(a[2]) if len(a) > 2 else 0)
