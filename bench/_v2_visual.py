"""Framework v2, evidence line 6 (research/P17_RESEARCH.md): side-by-side crops, chosen by rule before viewing.
Per in-domain set: the 2 tiles with the highest input mid-band power (0.10-0.30 c/px) and the 1 tile with the highest input
gradient RMS (if it is one of the first two, the next highest). For each, P16 ('P15 HQ') and the candidate are rendered at
the strength that gives g_mid 1.15 and 1.25 on that tile (interpolated over the strength grid), and a 256x256 centre crop
is saved as one PNG: rows = 1.15, 1.25; columns = input | P16 | candidate | reference; 2x nearest-neighbour.
Output to bench/ext/v2_visual/ (ignored; local review only).
usage: python _v2_visual.py <candidate-set> "<candidate series>" [sets...]"""
import sys
from pathlib import Path
import numpy as np, torch
import torch.nn.functional as F
from PIL import Image
import ng_sets, p17_sets  # noqa: F401
from _p9_pareto import data, spec_power
from _ng_eval import grad_rms
from methods import luma
from common import q8

S_GRID = (0.2, 0.4, 0.8, 1.2, 1.6, 2.4, 3.2)
OUT = Path(__file__).parent / "ext" / "v2_visual"
SETS = ("qrisp_test", "qrisp_train", "qrisp_train2", "arm_nss", "fh6_dev")


def crop(t, c=256):
    h, w = t.shape[-2:]; y0, x0 = (h - c) // 2, (w - c) // 2
    return F.interpolate(t[..., y0:y0 + c, x0:x0 + c], scale_factor=2, mode="nearest")


@torch.inference_mode()
def main(cset, cand, sets):
    OUT.mkdir(parents=True, exist_ok=True)
    allc = ng_sets.SETS[cset]()
    import ng_proto as ng
    p16 = {S: ng.p15(S) for S in S_GRID}
    cands = {S: allc[f"{cand} S{S}"] for S in S_GRID}
    for split in sets:
        tiles = []
        for grp, x, ref in data(split):
            for i in range(x.shape[0]):
                l = luma(x[i:i + 1])[:, 0]
                tiles.append((float(spec_power(l, 0.10, 0.30)), float(grad_rms(l)), grp, x[i:i + 1], ref[i:i + 1]))
        by_mid = sorted(range(len(tiles)), key=lambda k: -tiles[k][0])
        by_grad = [k for k in sorted(range(len(tiles)), key=lambda k: -tiles[k][1]) if k not in by_mid[:2]]
        for n, k in enumerate(by_mid[:2] + by_grad[:1]):
            _, _, grp, x, ref = tiles[k]
            pin = spec_power(luma(x)[:, 0], 0.10, 0.30)
            rows = []
            for t in (1.15, 1.25):
                a, ga = at_gmid(p16, x, pin, t); b, gb = at_gmid(cands, x, pin, t)
                if a is None or b is None: print(split, grp, t, "out of range", ga, gb); continue
                rows.append(torch.cat([crop(v) for v in (x, a, b, ref)], -1))
            if rows:
                img = torch.cat(rows, -2)[0].clamp(0, 1).permute(1, 2, 0).cpu().numpy()
                p = OUT / f"{split}_{n}_{grp}.png"
                Image.fromarray((img * 255 + 0.5).astype(np.uint8)).save(p); print("saved", p)


def at_gmid(cands, x, pin, t):
    gs, ys = [], []
    for S in S_GRID:
        y = q8(cands[S](x)[:, :3].clamp(0, 1)); ys.append(y)
        gs.append(float((spec_power(luma(y)[:, 0], 0.10, 0.30) / pin).sqrt()))
    if not (gs[0] <= t <= gs[-1]): return None, gs
    i = int(np.searchsorted(gs, t)); i = min(max(i, 1), len(gs) - 1)
    w = (t - gs[i - 1]) / (gs[i] - gs[i - 1])
    # both series: blend of the two neighbouring grid outputs (same treatment for P16 and the candidate)
    return q8((1 - w) * ys[i - 1] + w * ys[i]), gs


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:] or SETS)
