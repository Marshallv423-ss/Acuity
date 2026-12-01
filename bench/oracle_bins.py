"""Oracle analysis (Claude, phase 3): how much could a severity-adaptive linear restoration gain, and which local cues
predict the optimal gains? Per-bin least-squares fit of (truth - input) luma onto the three 13-tap bands
(near, diag, far) on the BSDS train split, with bins over candidate cues. Read-only analysis; no shader change."""
import json
import sys
from pathlib import Path

import torch

from benchmark_spatial import datasets
from candidate_ref import hq_overlap_ratio
from methods import taps
from spatial_models import EPS

LUMA = torch.tensor([0.2126, 0.7152, 0.0722], device="cuda").view(1, 3, 1, 1)
B = 8  # border excluded


def features(x):
    y = (x * LUMA).sum(1, keepdim=True)
    t = taps(y, 2)
    c = t(0, 0)
    n, s, w, e = t(0, -1), t(0, 1), t(-1, 0), t(1, 0)
    nw, ne, sw, se = t(-1, -1), t(1, -1), t(-1, 1), t(1, 1)
    nn, ss, ww, ee = t(0, -2), t(0, 2), t(-2, 0), t(2, 0)
    near = c - 0.25 * (n + s + w + e)
    diag = c - 0.25 * (nw + ne + sw + se)
    far = c - 0.25 * (nn + ss + ww + ee)
    row = torch.cat([c, n, s, w, e, nw, ne, sw, se], 1)
    span = row.amax(1, keepdim=True) - row.amin(1, keepdim=True)
    r = hq_overlap_ratio(x[:, 1:2])
    nyq = (near.abs() / (span + EPS)).clamp(0, 1)
    # Local spectral position: pooled far-band vs near-band magnitude over the 3x3 block (4 for very smooth, 0 at Nyquist).
    pool = lambda v: torch.nn.functional.avg_pool2d(torch.nn.functional.pad(v, (1, 1, 1, 1), mode="replicate"), 3, 1)
    cen = pool(far.abs()) / (pool(near.abs()) + EPS)
    return y, near, diag, far, span, r, nyq, cen


def crop(v):
    return v[..., B:-B, B:-B].reshape(-1)


def binned_fit(X, t, idx, nbins):
    """Per-bin normal equations; returns gains (nbins, k), count, and residual SSE with and without the fit."""
    k = X.shape[1]
    xtx = torch.zeros(nbins, k, k, device=X.device, dtype=torch.float64)
    xty = torch.zeros(nbins, k, device=X.device, dtype=torch.float64)
    xd = X.double()
    outer = (xd[:, :, None] * xd[:, None, :]).reshape(-1, k * k)
    xtx.view(nbins, -1).index_add_(0, idx, outer)
    xty.index_add_(0, idx, xd * t.double()[:, None])
    cnt = torch.bincount(idx, minlength=nbins)
    return xtx, xty, cnt


def main(count=48):
    ids, truth, inputs = datasets("train", count)
    nb_r, nb_s, nb_n = 12, 5, 4
    edges_s = torch.tensor([0.01, 0.03, 0.08, 0.2], device="cuda")
    acc = {}
    per_variant = {}
    for fam, name, x in inputs:
        x = x.cuda()
        y, near, diag, far, span, r, nyq, cen = features(x)
        tgt = crop((truth * LUMA).sum(1, keepdim=True) - y)
        X = torch.stack([crop(near), crop(diag), crop(far)], 1)
        rb = (crop(r) * nb_r).long().clamp(0, nb_r - 1)
        sb = torch.bucketize(crop(span), edges_s)
        nbin = (crop(nyq) * nb_n).long().clamp(0, nb_n - 1)
        idx = (rb * nb_s + sb) * nb_n + nbin
        nb = nb_r * nb_s * nb_n
        xtx, xty, cnt = binned_fit(X, tgt, idx, nb)
        for key in (fam, "all-soft" if fam != "sharp" else "sharp", f"{fam}/{name}"):
            a = acc.setdefault(key, [0, 0, 0, 0.0])
            a[0] = a[0] + xtx; a[1] = a[1] + xty; a[2] = a[2] + cnt; a[3] += float((tgt.double() ** 2).sum())
        per_variant[f"{fam}/{name}"] = (X, tgt, idx)
    # Fit on all variants pooled (the realistic shader situation: one model must serve every degradation).
    pooled = [sum(acc[k][i] for k in ("sharp", "all-soft")) for i in range(3)]
    ridge = 1e-9 * torch.eye(3, device="cuda", dtype=torch.float64)
    g_pool = torch.linalg.solve(pooled[0] + ridge, pooled[1].unsqueeze(-1)).squeeze(-1)
    g_glob = torch.linalg.solve(pooled[0].sum(0) + ridge, pooled[1].sum(0))
    out = {"global_gain": g_glob.tolist(), "variants": {}}
    print("global pooled gains (near, diag, far):", [round(v, 3) for v in g_glob.tolist()])
    for key, (X, tgt, idx) in per_variant.items():
        xtx, xty, cnt = acc[key][:3]
        g_own = torch.linalg.solve(xtx + ridge, xty.unsqueeze(-1)).squeeze(-1)  # per-variant oracle, binned
        g_one = torch.linalg.solve(xtx.sum(0) + ridge, xty.sum(0))              # per-variant oracle, single gain
        base = max(float((tgt.double() ** 2).sum()), 1e-12)
        def sse(pred):
            return float(((tgt.double() - pred) ** 2).sum()) / base
        Xd = X.double()
        row = {"oracle_binned": sse((Xd * g_own[idx]).sum(1)), "oracle_global": sse(Xd @ g_one),
               "pooled_binned": sse((Xd * g_pool[idx]).sum(1)), "pooled_global": sse(Xd @ g_glob),
               "oracle_gain": g_one.tolist()}
        out["variants"][key] = row
        print(f"{key:22s} resid/input  oracle-bin {row['oracle_binned']:.3f}  oracle-1 {row['oracle_global']:.3f}  "
              f"pooled-bin {row['pooled_binned']:.3f}  pooled-1 {row['pooled_global']:.3f}  gain {[round(v, 2) for v in g_one.tolist()]}")
    # How pooled binned gains vary with r (averaged over span/nyq bins weighted by count).
    cnt = pooled[2].view(nb_r, nb_s, nb_n).double()
    g = g_pool.view(nb_r, nb_s, nb_n, 3)
    print("pooled gains vs r bin (count-weighted over span/nyq):")
    for i in range(nb_r):
        w = cnt[i] / cnt[i].sum().clamp_min(1)
        print(f"  r {i / nb_r:.2f}-{(i + 1) / nb_r:.2f}  n={int(cnt[i].sum()):8d}  " +
              " ".join(f"{float((g[i, ..., k] * w).sum()):6.2f}" for k in range(3)))
    Path("research/claude_oracle_bins.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 48)
