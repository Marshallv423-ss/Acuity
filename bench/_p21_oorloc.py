"""P21 S1: where does a candidate's extra out-of-range excess (output beyond the reference's 3x3 luma range) sit?
Per tile at equal Strength: excess maps for A and B; the extra (B - A, positive) is split by the input structure at
the pixel: thin-peak centre (centre a peak by > 0.3 of the 3x3 range), within 1 px of a thin peak (flank), strong edge
(central gradient > 0.25 of range, not near a peak), other. Reports the share of the extra excess in each class and
the share of pixels in each class, and per class the luma RMSE of A and B vs the reference (codes). usage: python _p21_oorloc.py out.json A.fx B.fx S[,S_B] split [split ...]"""
import json, sys
from pathlib import Path
import torch, torch.nn.functional as F
import native_baselines as _nb, os
if os.environ.get("P20_WORK"):
    _nb.WORK = Path(os.environ["P20_WORK"]).resolve(); _nb.WORK.mkdir(parents=True, exist_ok=True)
from _p9_pareto import data
from acuity_gpu import draw
from candidate_ref import Controls
from methods import luma
from common import q8


def nb(L):
    p = F.pad(L[None, None], (1, 1, 1, 1), mode="replicate")[0, 0]
    return [p[1 + dy:p.shape[0] - 1 + dy, 1 + dx:p.shape[1] - 1 + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1)]


def excess(y, ref):
    r = nb(ref); hi = torch.stack(r).max(0).values; lo = torch.stack(r).min(0).values
    return (y - hi).clamp(min=0) + (lo - y).clamp(min=0)


@torch.inference_mode()
def main(out, sa, sb, S, *splits):
    Sa, _, Sb = S.partition(","); Sa = float(Sa); Sb = float(Sb or Sa); res = {}
    for split in splits:
        tot = {k: 0.0 for k in ("peak", "flank", "edge", "other")}; cnt = dict(tot); n = 0
        sq = {k: [0.0, 0.0, 0] for k in tot}
        for grp, x, ref in data(split):
            for i in range(x.shape[0]):
                xi = x[i].float()
                ya, yb = (luma(q8(draw(xi, Controls(strength=st), compute=False, shader=Path(sh).resolve())[:3].clamp(0, 1)[None]))[0, 0] for sh, st in ((sa, Sa), (sb, Sb)))
                L = luma(xi[None])[0, 0]; R = luma(ref[i:i + 1].float())[0, 0]
                extra = (excess(yb, R) - excess(ya, R)).clamp(min=0)
                v = nb(L); c = v[4]; n_, s_, w_, e_ = v[1], v[7], v[3], v[5]; nw, ne, sw, se = v[0], v[2], v[6], v[8]
                con = torch.stack(v).max(0).values - torch.stack(v).min(0).values + 1e-6
                pk = torch.stack([c - torch.maximum(w_, e_), c - torch.maximum(n_, s_), c - torch.maximum(nw, se), c - torch.maximum(ne, sw),
                                  torch.minimum(w_, e_) - c, torch.minimum(n_, s_) - c, torch.minimum(nw, se) - c, torch.minimum(ne, sw) - c]).max(0).values
                peak = pk > 0.3 * con
                flank = (F.max_pool2d(peak[None, None].float(), 3, 1, 1)[0, 0] > 0) & ~peak
                edge = (((e_ - w_).abs() + (s_ - n_).abs()) * 0.5 > 0.25 * con) & ~peak & ~flank & (con > 8 / 255)
                other = ~peak & ~flank & ~edge
                for k, m in (("peak", peak), ("flank", flank), ("edge", edge), ("other", other)):
                    tot[k] += float(extra[m].sum()); cnt[k] += float(m.float().mean())
                    sq[k][0] += float(((ya - R)[m] ** 2).sum()); sq[k][1] += float(((yb - R)[m] ** 2).sum()); sq[k][2] += int(m.sum())
                n += 1
            if n >= 16: break
        s = sum(tot.values()) + 1e-12
        rm = {k: [255 * (v[0] / max(v[2], 1)) ** 0.5, 255 * (v[1] / max(v[2], 1)) ** 0.5] for k, v in sq.items()}
        res[split] = {"extra_share": {k: v / s for k, v in tot.items()}, "pixel_share": {k: v / n for k, v in cnt.items()}, "extra_total": s, "luma_rmse_codes_AB": rm}
        print(split, "luma RMSE vs reference, codes, A -> B:", " ".join(f"{k} {a:.3f}->{b:.3f}" for k, (a, b) in rm.items()), flush=True)
        print(split, "extra excess share:", " ".join(f"{k} {100 * v / s:.0f}%" for k, v in tot.items()),
              "| pixel share:", " ".join(f"{k} {100 * v / n:.0f}%" for k, v in cnt.items()), flush=True)
    json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:])
