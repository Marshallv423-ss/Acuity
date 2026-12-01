"""Oracle analysis 2 (Claude, phase 3): which local cues let ONE binned linear restoration approach the per-variant
MSE oracle? Fit pooled over sharp+blur+upscale on BSDS train; report residual/input energy per variant."""
import sys
import torch
import torch.nn.functional as F
from benchmark_spatial import datasets
from oracle_bins import features, crop

LUMA = torch.tensor([0.2126, 0.7152, 0.0722], device="cuda").view(1, 3, 1, 1)


def qbin(v, edges):
    return torch.bucketize(v, torch.tensor(edges, device=v.device))


CUES = {
    "r12": lambda f: [(f["r"], [i / 12 for i in range(1, 12)])],
    "r12.span5.nyq4": lambda f: [(f["r"], [i / 12 for i in range(1, 12)]), (f["span"], [0.01, 0.03, 0.08, 0.2]), (f["nyq"], [0.25, 0.5, 0.75])],
    "cen12": lambda f: [(f["cen"], [0.2, 0.4, 0.6, 0.8, 1.0, 1.25, 1.5, 1.8, 2.1, 2.5, 3.0])],
    "r12.cen8": lambda f: [(f["r"], [i / 12 for i in range(1, 12)]), (f["cen"], [0.4, 0.8, 1.2, 1.6, 2.0, 2.5, 3.0])],
    "r12.cen8.span5": lambda f: [(f["r"], [i / 12 for i in range(1, 12)]), (f["cen"], [0.4, 0.8, 1.2, 1.6, 2.0, 2.5, 3.0]), (f["span"], [0.01, 0.03, 0.08, 0.2])],
    "r12.cen8.span5.nyq4": lambda f: [(f["r"], [i / 12 for i in range(1, 12)]), (f["cen"], [0.4, 0.8, 1.2, 1.6, 2.0, 2.5, 3.0]), (f["span"], [0.01, 0.03, 0.08, 0.2]), (f["nyq"], [0.25, 0.5, 0.75])],
}


def main(count=32, fams=("sharp", "blur", "upscale")):
    ids, truth, inputs = datasets("train", count)
    data = []
    for fam, name, x in inputs:
        if fam not in fams:
            continue
        x = x.cuda()
        y, near, diag, far, span, r, nyq, cen = features(x)
        f = {"r": crop(r), "span": crop(span), "nyq": crop(nyq), "cen": crop(cen)}
        X = torch.stack([crop(near), crop(diag), crop(far)], 1).double()
        t = crop((truth * LUMA).sum(1, keepdim=True) - y).double()
        data.append((f"{fam}/{name}", X, t, f))
    ridge = 1e-9 * torch.eye(3, device="cuda", dtype=torch.float64)
    print(f"{'variant':20s} " + " ".join(f"{k:>14s}" for k in ["oracle-1", *CUES]))
    res = {}
    for cname, cue in CUES.items():
        idxs, nb = [], None
        for key, X, t, f in data:
            parts = cue(f)
            idx = torch.zeros_like(t, dtype=torch.long)
            nb = 1
            for v, edges in parts:
                idx = idx * (len(edges) + 1) + qbin(v, edges)
                nb *= len(edges) + 1
            idxs.append(idx)
        xtx = torch.zeros(nb, 9, device="cuda", dtype=torch.float64)
        xty = torch.zeros(nb, 3, device="cuda", dtype=torch.float64)
        for (key, X, t, f), idx in zip(data, idxs):
            xtx.index_add_(0, idx, (X[:, :, None] * X[:, None, :]).reshape(-1, 9))
            xty.index_add_(0, idx, X * t[:, None])
        g = torch.linalg.solve(xtx.view(nb, 3, 3) + ridge, xty.unsqueeze(-1)).squeeze(-1)
        for (key, X, t, f), idx in zip(data, idxs):
            base = max(float((t ** 2).sum()), 1e-12)
            res.setdefault(key, {})[cname] = float(((t - (X * g[idx]).sum(1)) ** 2).sum()) / base if key != "sharp/native" else float(((X * g[idx]).sum(1) ** 2).mean()) * 1e6
    for key, X, t, f in data:
        g1 = torch.linalg.solve(X.T @ X + ridge, X.T @ t)
        base = max(float((t ** 2).sum()), 1e-12)
        o = float(((t - X @ g1) ** 2).sum()) / base if key != "sharp/native" else 0.0
        print(f"{key:20s} {o:14.3f} " + " ".join(f"{res[key][c]:14.3f}" for c in CUES))
    print("(sharp/native row: mean squared change x1e6)")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 32)
