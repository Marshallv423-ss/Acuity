"""P17-L1: can the oracle's per-tile gain (_p17_oracle.oracle_gain) be predicted from the input alone?
Per 32x32 tile: input-only features (log band/fine/coarse energy and their ratios, P16's regional multiplier and noise
floor, structure-tensor coherence, mean luma, gradient energy) -> target log G (oracle gain on P16's S0.8 correction).
Ridge regression, leave-one-clip-out over the dev families; reports R^2 overall and per family, and the R^2 of P16's
own regional multiplier m as a one-feature baseline. Writes the fitted model (features standardisation + weights).
Usage: python _p17_predict.py <out.json> [splits...]  (default: dev fh6_dev)"""
import json, sys
import numpy as np, torch
import candidate_ref as cr
import ng_proto as ng
from _p9_pareto import data
from methods import luma
from _p17_oracle import band, tile_mean, p16, oracle_gain

T = 32
NAMES = ("log_band", "log_fine", "log_coarse", "fine_band", "band_coarse", "m", "log_noise", "coh", "mean_y", "log_grad", "band_noise")


def features(x):
    lx = luma(x)
    fine = lx - ng.gblur(lx, 0.6); b = band(lx); coarse = ng.gblur(lx, 1.6) - ng.gblur(lx, 4.0)
    eb, ef, ec = (tile_mean(v * v, T) + 1e-9 for v in (b, fine, coarse))
    m, quiet = cr.regional(x[:, :3], 1)
    _, _, coh = ng.structure(ng.ylum(x))
    gx = lx[..., :, 2:] - lx[..., :, :-2]; gy = lx[..., 2:, :] - lx[..., :-2, :]
    g2 = torch.nn.functional.pad(gx.square(), (1, 1)) + torch.nn.functional.pad(gy.square(), (0, 0, 1, 1))
    nz = tile_mean(quiet, T) + 1e-6
    f = [eb.log(), ef.log(), ec.log(), (ef / eb).log(), (eb / ec).log(), tile_mean(m, T), nz.log(),
         tile_mean(coh, T), tile_mean(lx, T), (tile_mean(g2, T) + 1e-9).log(), (eb / nz.square()).log()]
    return torch.cat(f, 1)


def tile_gain(x, ref):
    lx, lr = luma(x), luma(ref)
    d = (p16(x, 0.8)[:, :3] - x[:, :3]).mean(1, keepdim=True)
    bx, bd, br = band(lx), band(d), band(lr)
    A, B = tile_mean(bd * bd, T), tile_mean(bx * bd, T)
    C = tile_mean(bx * bx, T) - tile_mean(br * br, T)
    disc = B * B - A * C
    G = torch.where(disc >= 0, (-B + disc.clamp_min(0).sqrt()) / A.clamp_min(1e-12), -B / A.clamp_min(1e-12))
    ok = A > 1e-10
    return G.clamp(0, 4), ok


@torch.inference_mode()
def collect(splits):
    X, Y, grp, fam = [], [], [], []
    for split in splits:
        for i, (g, x, ref) in enumerate(data(split)):
            f = features(x); G, ok = tile_gain(x, ref)
            f = f.permute(0, 2, 3, 1).reshape(-1, f.shape[1]); G = G.reshape(-1); ok = ok.reshape(-1)
            X.append(f[ok].cpu().numpy()); Y.append(np.log(G[ok].cpu().numpy() + 0.05))
            grp += [f"{split}:{g}"] * int(ok.sum()); fam += [split] * int(ok.sum())
    return np.concatenate(X), np.concatenate(Y), np.array(grp), np.array(fam)


def ridge(X, y, lam=1.0):
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = np.c_[(X - mu) / sd, np.ones(len(X))]
    w = np.linalg.solve(Z.T @ Z + lam * np.eye(Z.shape[1]), Z.T @ y)
    return mu, sd, w


def predict(model, X):
    mu, sd, w = model
    return np.c_[(X - mu) / sd, np.ones(len(X))] @ w


def r2(y, p):
    return 1 - np.sum((y - p) ** 2) / np.sum((y - y.mean()) ** 2)


def main(out, splits):
    X, y, grp, fam = collect(splits)
    pred, pred_m = np.zeros_like(y), np.zeros_like(y)
    for g in np.unique(grp):  # leave-one-clip-out
        tr, te = grp != g, grp == g
        pred[te] = predict(ridge(X[tr], y[tr]), X[te])
        pred_m[te] = predict(ridge(X[tr][:, [5]], y[tr]), X[te][:, [5]])
    res = {"n_tiles": int(len(y)), "r2_all": float(r2(y, pred)), "r2_m_only": float(r2(y, pred_m)),
           "target_mean": float(y.mean()), "target_std": float(y.std())}
    for f in np.unique(fam):
        k = fam == f
        res[f"r2_{f}"] = float(r2(y[k], pred[k])); res[f"r2_m_{f}"] = float(r2(y[k], pred_m[k]))
    full = ridge(X, y)
    res["model"] = {"features": NAMES, "mu": full[0].tolist(), "sd": full[1].tolist(), "w": full[2].tolist(), "tile": T}
    corr = {n: float(np.corrcoef(X[:, j], y)[0, 1]) for j, n in enumerate(NAMES)}
    res["corr"] = corr
    print(json.dumps({k: v for k, v in res.items() if k != "model"}, indent=1))
    json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:] or ["dev", "fh6_dev"])
