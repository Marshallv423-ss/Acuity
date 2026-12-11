"""P21 C1: calibrate the confidence mapping (RATIO, TRANSITION) of an alternative slope-overlap estimator so that its
confidence distribution matches P20's on the fit splits (equal confidence budget; only the allocation differs).
Estimators: axis (P20, 18 H/V triplets of the 3x3 block), d1 (axis + 18 diagonal triplets, equal weight).
Weights: per-pixel total variation of the axis triplets (where the correction is not negligible).
usage: python _p21_rcal.py out.json split [split ...]   (env P21_RCAL_N images per split, default 8)"""
import json, os, sys
import torch
import torch.nn.functional as F
import _p9_pareto as pp
from candidate_ref import slope_cue

R0, T0, EPS = 0.225806, 0.304537, 1e-6


def shift(q, dx, dy):
    return torch.roll(q, (-dy, -dx), (2, 3))


def evidence(q, pairs):
    ov = tv = 0
    for (lx, ly), (rx, ry) in pairs:
        a = q - shift(q, lx, ly); b = shift(q, rx, ry) - q
        ov = ov + torch.where(a * b > 0, torch.minimum(a.abs(), b.abs()), torch.zeros_like(a))
        tv = tv + a.abs() + b.abs()
    box = lambda m: F.avg_pool2d(F.pad(m, (1, 1, 1, 1), mode="replicate"), 3, 1) * 9
    return box(ov), box(tv)


AXIS = (((-1, 0), (1, 0)), ((0, -1), (0, 1)))
DIAG = (((-1, -1), (1, 1)), ((1, -1), (-1, 1)))


@torch.inference_mode()
def main(out, splits):
    n = int(os.environ.get("P21_RCAL_N", "8"))
    ra, rd, wt = [], [], []
    for split in splits:
        for i, (_, x, _) in enumerate(pp.data(split)):
            if i >= n: break
            q = slope_cue(x.float().cpu(), 1)
            oa, ta = evidence(q, AXIS); od, td = evidence(q, DIAG)
            k = (slice(None), slice(None), slice(3, -3), slice(3, -3))
            ra.append((2 * oa / (ta + 9 * EPS))[k].flatten())
            rd.append((2 * (oa + od) / (ta + td + 18 * EPS))[k].flatten())
            wt.append(ta[k].flatten())
    ra, rd, wt = torch.cat(ra), torch.cat(rd), torch.cat(wt)
    keep = wt > 1e-3
    ra, rd, wt = ra[keep], rd[keep], wt[keep]

    def wq(v, p):  # weighted quantile
        o = torch.argsort(v); c = torch.cumsum(wt[o], 0); c = c / c[-1]
        return float(v[o][torch.searchsorted(c, torch.tensor(p))])

    def wcdf(v, t):
        return float(wt[v <= t].sum() / wt.sum())

    p0, p1 = wcdf(ra, R0), wcdf(ra, R0 + T0)  # P20: share at confidence 0 / below confidence 1
    r = wq(rd, p0); t = wq(rd, p1) - r
    conf = lambda v, R, T: ((v - R) / T).clamp(0, 1)
    res = {"splits": splits, "n": n, "pixels": int(wt.numel()), "p_conf0": p0, "p_below1": p1,
           "d1_ratio": r, "d1_transition": t,
           "mean_conf_p20": float((conf(ra, R0, T0) * wt).sum() / wt.sum()),
           "mean_conf_d1_p20map": float((conf(rd, R0, T0) * wt).sum() / wt.sum()),
           "mean_conf_d1_refit": float((conf(rd, r, t) * wt).sum() / wt.sum())}
    print(json.dumps(res, indent=1))
    json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
