"""Fit Acuity parameters: minimize mean LPIPS over degradation sets (train split) + lam * temporal flicker."""
import sys, json, torch, torch.nn.functional as F
from common import *
import common
from acuity import acuity

TRAIN = list(range(0, 24, 2))
TEST = list(range(1, 24, 2))


def split(sets, idx):
    return {k: (d[idx], g[idx]) for k, (d, g) in sets.items()}


def lp_t(x, y):
    common.lpips_score(x[:1], y[:1])  # init
    return common._lp(x * 2 - 1, y * 2 - 1).mean()


def flicker_t(fn, ins, refs):
    outs = [(fn(x) * LUMA).sum(1) for x in ins]
    rl = [(r * LUMA).sum(1) for r in refs]
    s = 0
    for t in range(len(outs) - 1):
        s = s + ((outs[t + 1] - outs[t]) - (rl[t + 1] - rl[t]))[:, 8:-8, 8:-8].abs().mean()
    return s / (len(outs) - 1) * 1000


def transform(raw):
    sp = F.softplus
    return dict(A=raw[0], B=raw[1], Fr=raw[2], k=sp(raw[3]) + 1e-3, qc=torch.sigmoid(raw[4]), q0=sp(raw[5]) + 1e-2,
                ov_rel=sp(raw[6]), ov_abs=sp(raw[7]) * 0.01, kY=torch.sigmoid(raw[8]) * 0.9)


def inv_init():
    import math
    isp = lambda v: math.log(math.expm1(v))
    return torch.tensor([0.8, 0.0, 0.0, isp(0.3), -1.0, isp(0.3), isp(0.1), isp(0.4), -3.0], device=DEV)


def fit(lam, steps=250, opts=None, fixed=None, verbose=True):
    opts = opts or {}
    sets = split(make_sets(), TRAIN)
    ins, refs = temporal_sequence(n_frames=8, n_imgs=8)
    ins = [i[[0, 2, 4, 6]] for i in ins]; refs = [r[[0, 2, 4, 6]] for r in refs]
    raw = inv_init().requires_grad_(True)
    opt = torch.optim.Adam([raw], lr=0.03)
    for it in range(steps):
        p = transform(raw)
        if fixed:
            p.update({k: torch.tensor(v, device=DEV) for k, v in fixed.items()})
        fn = lambda x: acuity(x, p, **opts)
        loss_lp = sum(lp_t(fn(d), g) for d, g in sets.values()) / len(sets)
        loss_f = flicker_t(fn, ins, refs) if lam > 0 else torch.zeros((), device=DEV)
        loss = loss_lp + lam * loss_f / 1000
        opt.zero_grad(); loss.backward(); opt.step()
        if verbose and (it % 50 == 0 or it == steps - 1):
            print(f"  it {it:3d} lp {loss_lp.item():.4f} flick {loss_f.item():.2f}", flush=True)
    p = {k: float(v) for k, v in transform(raw.detach()).items()}
    if fixed:
        p.update(fixed)
    return p


def report(name, fn, idx=TEST):
    sets = split(make_sets(), idx)
    r = evaluate(fn, sets)
    lp = [r[k]['lpips'] for k in sets]
    fl = temporal_flicker(fn)
    ng = noise_gain(fn)
    ew, eo = edge_probe(fn)
    print(f"{name:30s} meanLP {sum(lp)/len(lp):.4f} | " + ' '.join(f"{v:.4f}" for v in lp)
          + f" | flick {fl:5.2f} noise {ng:.2f} edge w {ew:.2f} os {eo:4.1f}% haloS {r['sharp_src']['halo']:.2f}", flush=True)
    return sum(lp) / len(lp), fl, ng, ew, eo


if __name__ == '__main__':
    lams = [float(a) for a in sys.argv[1:]] or [0.0, 1.0, 3.0]
    out = {}
    for lam in lams:
        print(f"lam={lam}")
        p = fit(lam)
        print('  params', {k: round(v, 4) for k, v in p.items()})
        report(f"Acuity lam={lam}", lambda x: acuity(x, p))
        out[lam] = p
    json.dump(out, open('fit_params.json', 'w'), indent=1)
