"""P17-L2: end-to-end learned spatial allocation. A tiny MLP maps per-tile (32 px) input-only features
(_p17_predict.features) to a gain G = exp(o) that multiplies P16's own S0.8 correction d (bilinear upsampled).
Trained on CGVQD dev + FH6 dev random crops to minimise LPIPS at matched gradient energy: the penalty ties g_grad(x + k*G*d)
to g_grad(x + k*d) for k drawn in [1, 2]. Evaluated on a held-aside split (default CGVQD val, the selection split) as
series U a{k} (uniform) and L a{k} (learned) for _ng_matched.py.
Usage: python _p17_alloc.py train <model.pt> [steps]
       python _p17_alloc.py eval <model.pt> <split> <out.json>"""
import json, sys, random, time
import torch
import torch.nn.functional as F
import lpips
import ng_proto as ng
from _p9_pareto import data, spec_power
from _ng_eval import grad_rms
from _p17_predict import features, T
from _p17_oracle import p16, K_GRID
from restoration_metrics import ImageMetrics
from methods import luma
from common import q8


def net_new(nf=11):
    return torch.nn.Sequential(torch.nn.Linear(nf, 24), torch.nn.GELU(), torch.nn.Linear(24, 24), torch.nn.GELU(), torch.nn.Linear(24, 1)).cuda()


def gain_map(net, mu, sd, f, h, w):
    z = ((f - mu.view(1, -1, 1, 1)) / sd.view(1, -1, 1, 1)).permute(0, 2, 3, 1)
    G = net(z).permute(0, 3, 1, 2).clamp(-3, 1.5).exp()
    return F.interpolate(G, scale_factor=T, mode="bilinear", align_corners=False)[..., :h, :w]


def train(path, steps=600, crop=256, batch=8, seed=0):
    torch.manual_seed(seed); random.seed(seed)
    items = []
    with torch.inference_mode():
        for sp in ("dev", "fh6_dev"):
            for grp, x, r in data(sp):
                for k in range(x.shape[0]):
                    xi, ri = x[k:k + 1].clone(), r[k:k + 1].clone()
                    di = (p16(xi, 0.8)[:, :3] - xi[:, :3]).mean(1, keepdim=True)
                    items.append((xi, ri, di, features(xi)))
    items = [tuple(t.clone() for t in it) for it in items]  # leave inference mode (autograd needs normal tensors)
    allf = torch.cat([f.flatten(2) for *_, f in items], 2)[0]
    mu, sd = allf.mean(1), allf.std(1) + 1e-6
    net = net_new(); net[-1].weight.data.zero_(); net[-1].bias.data.zero_()  # start at G = 1 (= P16)
    opt = torch.optim.Adam(net.parameters(), 2e-3)
    lp = lpips.LPIPS(net="alex", verbose=False).cuda().eval()
    for p in lp.parameters(): p.requires_grad_(False)
    t0 = time.time()
    for it in range(steps):
        loss_l, xs = 0, []
        for _ in range(batch):
            x, r, d, f = random.choice(items)
            h, w = x.shape[-2:]; ti, tj = random.randint(0, (h - crop) // T), random.randint(0, (w - crop) // T)
            i, j = ti * T, tj * T
            xc, rc, dc = x[..., i:i + crop, j:j + crop], r[..., i:i + crop, j:j + crop], d[..., i:i + crop, j:j + crop]
            fc = f[..., ti:ti + crop // T, tj:tj + crop // T]
            k = random.uniform(1.0, 2.0)
            G = gain_map(net, mu, sd, fc, crop, crop)
            y = ng.apply_luma(xc, k * G * dc); yu = ng.apply_luma(xc, k * dc)
            lx = luma(xc)[:, 0]
            gl, gu = grad_rms(luma(y)[:, 0]) / grad_rms(lx), grad_rms(luma(yu)[:, 0]) / grad_rms(lx)
            loss_l = loss_l + lp(2 * y - 1, 2 * rc[:, :3] - 1).mean() + 20.0 * (gl - gu.detach()).square().mean()
        loss = loss_l / batch
        opt.zero_grad(); loss.backward(); opt.step()
        if it % 50 == 0 or it == steps - 1: print(f"{it} loss {float(loss):.4f} {time.time() - t0:.0f}s", flush=True)
    torch.save({"net": net.state_dict(), "mu": mu, "sd": sd}, path)


@torch.inference_mode()
def evaluate(path, split, out):
    ck = torch.load(path); net = net_new(); net.load_state_dict(ck["net"]); mu, sd = ck["mu"], ck["sd"]
    m = ImageMetrics("cuda", dists=False); rows = {}
    for i, (grp, x, ref) in enumerate(data(split)):
        d = (p16(x, 0.8)[:, :3] - x[:, :3]).mean(1, keepdim=True)
        G = gain_map(net, mu, sd, features(x), *x.shape[-2:])
        l0 = luma(x)[:, 0]; pm, ph, pg = spec_power(l0, .1, .3), spec_power(l0, .4, .5), grad_rms(l0)
        res = {}
        for k in K_GRID:
            for name, gm in (("U", 1.0), ("L", G)):
                y = q8(ng.apply_luma(x, k * gm * d)[:, :3]); ly = luma(y)[:, 0]; s = m.score(y, ref)
                r = {kk: float(torch.as_tensor(s[kk]).float().mean()) for kk in ("lpips", "psnr", "detail_rmse", "gradient_rmse", "texture_db", "low_detail_rmse")}
                r.update(g_mid=float((spec_power(ly, .1, .3) / pm).sqrt().mean()), g_hf=float((spec_power(ly, .4, .5) / ph).sqrt().mean()),
                         g_grad=float((grad_rms(ly) / pg).mean()), oor=float(torch.as_tensor(s["out_of_range"]).float().mean()))
                res[f"{name} a{k}"] = r
        res["_G"] = {"mean": float(G.mean()), "std": float(G.std())}
        rows.setdefault(grp, {})[f"{grp}#{i}"] = res
        print(f"{grp}#{i} G mean {float(G.mean()):.2f} std {float(G.std()):.2f}", flush=True)
    json.dump(rows, open(out, "w"), indent=0)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "train": train(a[1], int(a[2]) if len(a) > 2 else 600)
    else: evaluate(a[1], a[2], a[3])
