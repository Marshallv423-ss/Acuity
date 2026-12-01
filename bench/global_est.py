"""Frame-adaptive estimator study (Claude, phase 3). Do frame-global statistics predict the per-image least-squares
band gains (near, diag, far)? Fit on BSDS train, evaluate on val and the independent set (indep_data.py).
Score = residual luma energy relative to the input error, per variant, for: no change, per-image oracle,
predicted gains, and the best single pooled filter."""
import json
import sys

import torch
import torch.nn.functional as F

from benchmark_spatial import datasets
from oracle_bins import features, B

FLOOR = 0.58  # 1e-5 per pixel (RMS 0.003): weight floor so sharp images (zero input error) count like a mild variant
LUMA = torch.tensor([0.2126, 0.7152, 0.0722], device="cuda").view(1, 3, 1, 1)


def cropb(v):
    return v[..., B:-B, B:-B]


def frame_stats(x):
    """Per-image statistics (N, k). All are cheap to compute sparsely on the GPU."""
    y, near, diag, far, span, r, nyq, cen = features(x)
    g = x[:, 1:2]
    st = []
    for step in (1, 2):
        p = F.pad(g, (step,) * 4, mode="replicate")
        H, W = g.shape[-2:]
        ov = tv = 0
        for dx, dy in ((step, 0), (0, step)):
            l = p[..., step - dy:step - dy + H, step - dx:step - dx + W]
            rr = p[..., step + dy:step + dy + H, step + dx:step + dx + W]
            a, b = g - l, rr - g
            ov = ov + torch.where(a * b > 0, 2 * torch.minimum(a.abs(), b.abs()), torch.zeros_like(a))
            tv = tv + a.abs() + b.abs()
        st.append(cropb(ov).sum((1, 2, 3)) / cropb(tv).sum((1, 2, 3)).clamp_min(1e-6))
    n2, d2, f2 = (cropb(v).square().mean((1, 2, 3)) for v in (near, diag, far))
    # Immerkaer noise estimate on the lowest-span half of pixels.
    k = torch.tensor([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], device=x.device, dtype=torch.float32).view(1, 1, 3, 3)
    lap = cropb(F.conv2d(F.pad(y, (1,) * 4, mode="replicate"), k)).abs().flatten(1)
    sp = cropb(span).flatten(1)
    med = sp.median(1, keepdim=True).values
    sigma = (lap * (sp <= med)).sum(1) / (sp <= med).sum(1).clamp_min(1) * (torch.pi / 2) ** 0.5 / 6
    eps = 1e-7
    return torch.stack([st[0], st[1], torch.log((n2 + eps) / (f2 + eps)), torch.log((d2 + eps) / (f2 + eps)),
                        torch.log(sigma + 1e-4), torch.log(n2 + eps)], 1)


NAMES = ("R1", "R2", "logN/F", "logD/F", "lognoise", "logN2")


def collect(split, count, source="bsds"):
    if source == "bsds":
        ids, truth, inputs = datasets(split, count)
    else:
        import indep_data
        ids, truth, inputs = indep_data.datasets()
    ytrue = (truth * LUMA).sum(1, keepdim=True)
    rows = []
    for fam, name, x in inputs:
        x = x.cuda()
        y, near, diag, far, *_ = features(x)
        X = torch.stack([cropb(near), cropb(diag), cropb(far)], -1).flatten(1, 3).double()  # N, P, 3
        t = cropb(ytrue - y).flatten(1).double()
        xtx = X.transpose(1, 2) @ X
        xty = (X.transpose(1, 2) @ t.unsqueeze(-1)).squeeze(-1)
        g = torch.linalg.solve(xtx + 1e-9 * torch.eye(3, device="cuda", dtype=torch.float64), xty)
        rows.append(dict(fam=fam, name=name, stats=frame_stats(x).double(), g=g, xtx=xtx, xty=xty,
                         tt=(t * t).sum(1)))
    return rows


def resid(r, g):
    """Residual SSE for gains g (N,3) per image."""
    return r["tt"] - 2 * (g * r["xty"]).sum(1) + torch.einsum("ni,nij,nj->n", g, r["xtx"], g)


def design(s, mu, sd, deg=2):
    z = (s - mu) / sd
    cols = [torch.ones_like(z[:, :1]), z]
    if deg >= 2:
        k = z.shape[1]
        cols.append(torch.stack([z[:, i] * z[:, j] for i in range(k) for j in range(i, k)], 1))
    return torch.cat(cols, 1)


def fit(rows, use, deg=2, lam=1e-2):
    """Fit gains = A·phi(stats) minimizing pooled residual SSE (weighted by pixels, not by gain error)."""
    s = torch.cat([r["stats"][:, use] for r in rows])
    mu, sd = s.mean(0), s.std(0) + 1e-9
    P = design(s, mu, sd, deg)
    xtx = torch.cat([r["xtx"] for r in rows])
    xty = torch.cat([r["xty"] for r in rows])
    # Normalise each image's contribution by its input error so mild variants matter as much as severe ones.
    w = 1 / (torch.cat([r["tt"] for r in rows]) + FLOOR)
    m = P.shape[1]
    # gains_n = A (3 x m) phi_n ; SSE_n quadratic in vec(A): sum_n w_n (phi phi^T) kron xtx_n.
    H = torch.einsum("n,na,nb,nij->iajb", w, P, P, xtx).reshape(3 * m, 3 * m)
    bvec = torch.einsum("n,na,ni->ia", w, P, xty).reshape(3 * m)
    A = torch.linalg.solve(H + lam * torch.eye(3 * m, device="cuda", dtype=torch.float64), bvec).reshape(3, m)
    return lambda rr: design(rr["stats"][:, use], mu, sd, deg) @ A.T


def report(rows, predict, pooled, label):
    out = {}
    print(f"--- {label}: residual energy / input (lower is better)")
    print(f"{'variant':26s} {'oracle':>7s} {'pred':>7s} {'pooled':>7s}   pred gains (mean)")
    fams = {}
    for r in rows:
        tt = r["tt"] + FLOOR
        o = (resid(r, r["g"]) / tt).mean().item()
        gp = predict(r)
        p = (resid(r, gp) / tt).mean().item()
        q = (resid(r, pooled.expand_as(r["g"])) / tt).mean().item()
        key = f"{r['fam']}/{r['name']}"
        out[key] = dict(oracle=o, pred=p, pooled=q, gains=gp.mean(0).tolist(), oracle_gains=r["g"].mean(0).tolist())
        fams.setdefault(r["fam"], []).append((o, p, q))
        print(f"{key:26s} {o:7.3f} {p:7.3f} {q:7.3f}   {[round(v, 2) for v in gp.mean(0).tolist()]}"
              f" oracle {[round(v, 2) for v in r['g'].mean(0).tolist()]}")
    for f, v in fams.items():
        print(f"{'mean ' + f:26s} " + " ".join(f"{sum(c) / len(c):7.3f}" for c in zip(*v)))
    return out


def main(count_train=48, count_val=40):
    tr = collect("train", count_train)
    va = collect("val", count_val)
    ind = collect(None, None, "indep")
    xtx = sum(r["xtx"].sum(0) for r in tr)
    xty = sum(r["xty"].sum(0) for r in tr)
    pooled = torch.linalg.solve(xtx, xty)
    results = {}
    for use, deg in (((0,), 2), ((0, 1), 2), ((0, 2), 2), ((0, 1, 2, 4), 2), ((0, 1, 2, 3, 4, 5), 2),
                     ((0, 1, 2, 3, 4, 5), 1)):
        tag = "+".join(NAMES[i] for i in use) + f" deg{deg}"
        pr = fit(tr, list(use), deg)
        print(f"\n===== stats {tag}")
        results[tag] = {"val": report(va, pr, pooled, "val"), "indep": report(ind, pr, pooled, "indep")}
    json.dump(results, open("research/claude_global_est.json", "w"), indent=1)


if __name__ == "__main__":
    main(*(int(v) for v in sys.argv[1:]))
