"""P21 mirror A/B: shipping mirror (A) vs the mirror with candidate_ref toggles set by P21_TOGGLE (B), e.g.
P21_TOGGLE='LOCAL_GATE=("max", 2)'. Matched-g_mid report as _p20_sets.py; P20_TILES tiles (default 8).
usage: python _p21_mirrorab.py out.json split ..."""
import json, os, sys
import torch
from pathlib import Path
import candidate_ref as cr
import _p9_pareto
from _p9_pareto import data, spec_power
cr.BAND = _p9_pareto.SHIP_BAND  # _p9_pareto sets BAND = None (P8 baselines); restore the shipping band term
from _p20_sets import SS, KEYS, report
from restoration_metrics import ImageMetrics
from methods import luma
from common import q8


@torch.inference_mode()
def main(out, splits):
    N = int(os.environ.get("P20_TILES", "8")); name, val = os.environ["P21_TOGGLE"].split("=", 1)
    shipping = getattr(cr, name); candidate = eval(val)
    m = ImageMetrics("cuda", dists=True); res = json.load(open(out)) if Path(out).exists() else {}
    for split in splits:
        if split in res: continue
        rows = {f"{t} S{S}": {k: [] for k in KEYS + ("g_mid",)} for t in "AB" for S in SS}; n = 0
        for grp, x, ref in data(split):
            for i in range(x.shape[0]):
                if n >= N: break
                n += 1; xi, ri = x[i:i + 1], ref[i:i + 1]; pin = spec_power(luma(xi)[:, 0], 0.10, 0.30)
                for t, v in (("A", shipping), ("B", candidate)):
                    setattr(cr, name, v)
                    for S in SS:
                        y = q8(cr.spatial(xi[:, :3], cr.Controls(strength=S)).clamp(0, 1))
                        sc = m.score(y, ri); r = rows[f"{t} S{S}"]
                        for k in KEYS: r[k].append(float(torch.as_tensor(sc[k]).float().mean()))
                        r["g_mid"].append(float((spec_power(luma(y)[:, 0], 0.10, 0.30) / pin).sqrt().mean()))
            if n >= N: break
        setattr(cr, name, shipping)
        res[split] = rows; json.dump(res, open(out, "w")); report(split, rows)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
