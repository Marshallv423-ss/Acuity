"""Upper bound for frame-adaptive restoration (Claude, phase 3): per-variant least-squares 13-tap band filter
(fitted on the evaluated images themselves = oracle), plus the smooth range limiter and SetLuma apply.
Compared with current HQ on BSDS val. Purpose: decide whether frame-level severity adaptation is worth building."""
import sys
import torch
from benchmark_spatial import datasets
from candidate_ref import Controls, spatial, set_luma
from common import q8
from oracle_bins import features, crop
from restoration_metrics import ImageMetrics
from spatial_models import EPS
from methods import taps

LUMA = torch.tensor([0.2126, 0.7152, 0.0722], device="cuda").view(1, 3, 1, 1)
KEYS = ("lpips", "detail_rmse", "low_detail_rmse", "texture_db", "gradient_rmse", "frequency_mid", "frequency_high")


def band_filter(x, g, margin=0.0068):
    y, near, diag, far, span, r, nyq, cen = features(x)
    t = taps(y, 1)
    row = torch.cat([t(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)], 1)
    lo, hi = row.amin(1, keepdim=True), row.amax(1, keepdim=True)
    amount = g[0] * near + g[1] * diag + g[2] * far
    upper = hi - y + margin * span + EPS
    lower = y - lo + margin * span + EPS
    nrm = (amount / torch.where(amount >= 0, upper, lower)).square()
    delta = amount * torch.rsqrt((1 + nrm.square()).sqrt())
    return set_luma(x[:, :3], y, (y + delta).clamp(0, 1))


def main(count=20, scales=(1.0,)):
    ids, truth, inputs = datasets("val", count)
    m = ImageMetrics("cuda", dists=False)
    ytrue = (truth * LUMA).sum(1, keepdim=True)
    print(f"{'variant':20s} {'method':12s} " + " ".join(f"{k[:10]:>10s}" for k in KEYS))
    tot = {}
    for fam, name, x in inputs:
        x = x.cuda()
        y, near, diag, far, *_ = features(x)
        X = torch.stack([crop(near), crop(diag), crop(far)], 1).double()
        tg = crop(ytrue - y).double()
        g = torch.linalg.solve(X.T @ X + 1e-9 * torch.eye(3, device="cuda", dtype=torch.float64), X.T @ tg).float()
        outs = {"input": x, "HQ": spatial(x, Controls(), False)}
        for s in scales:
            outs[f"oracle x{s}"] = band_filter(x, g * s)
        for k, o in outs.items():
            sc = m.score(q8(o), truth)
            vals = {kk: sum(sc[kk]) / len(sc[kk]) for kk in KEYS}
            t = tot.setdefault(fam, {}).setdefault(k, {kk: [] for kk in KEYS})
            for kk in KEYS:
                t[kk].append(vals[kk])
            print(f"{fam + '/' + name:20s} {k:12s} " + " ".join(f"{vals[kk]:10.4f}" for kk in KEYS) + (f"   g={[round(v, 2) for v in g.tolist()]}" if k.startswith("oracle x1.0") else ""))
    print("--- family means")
    for fam, d in tot.items():
        for k, t in d.items():
            print(f"{fam:20s} {k:12s} " + " ".join(f"{sum(v) / len(v):10.4f}" for v in t.values()))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 20, tuple(float(v) for v in sys.argv[2:]) or (1.0,))
