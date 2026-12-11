"""P22: is a candidate's extra overshoot visible? Per tile at equal Strength, per-pixel out-of-range excess (output luma
beyond the reference's 3x3 luma range, 8-bit codes) for A and B. Reports, over all pixels of the split: the fraction of
pixels whose excess grows by > 0.5 / 1 / 2 / 4 codes, the 99th / 99.9th percentile and maximum of the growth, the same
quantiles of A's own excess (scale), and the per-tile maximum growth (worst case). Also the largest |B - A| output change.
usage: python _p22_oorvis.py out.json A.fx B.fx S split [split ...]   (env P20_TILES, default 16)"""
import json, os, sys
from pathlib import Path
import torch, torch.nn.functional as F
from _p9_pareto import data
from acuity_gpu import draw
from candidate_ref import Controls
from methods import luma as _luma


def luma(x):  # (C,H,W) -> (H,W)
    return _luma(x[None])[0, 0]


def excess(y, ref):
    r = luma(ref)[None]
    hi = F.max_pool2d(r, 3, 1, 1)[0]; lo = -F.max_pool2d(-r, 3, 1, 1)[0]
    v = luma(y)
    return 255 * ((v - hi).clamp_min(0) + (lo - v).clamp_min(0))


@torch.inference_mode()
def main(out, sa, sb, S, splits):
    N = int(os.environ.get("P20_TILES", "16")); res = {}
    for split in splits:
        ga, gb, dd, tmax = [], [], [], []
        n = 0
        for grp, x, ref in data(split):
            for i in range(x.shape[0]):
                if n >= N: break
                xi, ri = x[i, :3], ref[i, :3]
                a = draw(xi, Controls(strength=S), compute=False, shader=Path(sa).resolve())[:3]
                b = draw(xi, Controls(strength=S), compute=False, shader=Path(sb).resolve())[:3]
                ea, eb = excess(a, ri)[4:-4, 4:-4], excess(b, ri)[4:-4, 4:-4]
                g = (eb - ea).flatten(); ga.append(ea.flatten()); gb.append(g)
                dd.append(255 * (luma(b) - luma(a)).abs().max().item()); tmax.append(g.max().item()); n += 1
            if n >= N: break
        ea = torch.cat(ga); g = torch.cat(gb)
        q = lambda t, p: float(torch.quantile(t[torch.randperm(t.numel(), device=t.device)[:2_000_000]].float(), p))
        r = {"pixels": g.numel(), "frac_gt": {str(t): float((g > t).float().mean()) for t in (0.5, 1, 2, 4)},
             "frac_lt": {str(t): float((g < -t).float().mean()) for t in (0.5, 1, 2, 4)},
             "growth_p99": q(g, 0.99), "growth_p999": q(g, 0.999), "growth_max": float(g.max()),
             "A_excess_p99": q(ea, 0.99), "A_excess_p999": q(ea, 0.999), "A_excess_max": float(ea.max()),
             "tile_max_growth": tmax, "max_abs_change": max(dd)}
        res[split] = r
        print(f"{split:13s} S{S}: excess grows >0.5/1/2/4 codes on {', '.join(f'{100*v:.3f}%' for v in r['frac_gt'].values())} "
              f"(shrinks {', '.join(f'{100*v:.3f}%' for v in r['frac_lt'].values())}); growth p99 {r['growth_p99']:.2f} "
              f"p99.9 {r['growth_p999']:.2f} max {r['growth_max']:.1f}; A excess p99 {r['A_excess_p99']:.2f} p99.9 "
              f"{r['A_excess_p999']:.2f} max {r['A_excess_max']:.1f}; max |B-A| {r['max_abs_change']:.1f}", flush=True)
        Path(out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5:])
