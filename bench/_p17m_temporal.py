"""M2 (Tier 1, QRISP development data): what does Acuity's shipping multi-frame path, the temporal correction history
(candidate_ref.sequence = ACUITY_TEMPORAL=1, static-match blend of the previous correction), give on real moving
sequences of temporal (DLSS 2.2) and spatial (FSR 1.2) upscaler output, at matched intensity?
Per QRISP evaluation frame (qrisp_data.picks), the K previous frames of the same segment and the current one are cropped
to each accepted tile (with M margin) and run through sequence() at 60 fps (16.7 ms); the last output is scored.
Compared with P16 spatial on the same tile at matched family-mean g_mid 1.15 / 1.25 (Strength grid).
usage: python _p17m_temporal.py out.json [K]"""
import json, sys
import numpy as np, torch
import candidate_ref as cr
import ng_proto as ng
import qrisp_data as qd
from fh6_data import phase_shift, fourier_shift, _blur
from srgd_data import _img, TILES, M, T
from _p17m_multiframe import gmid, band
from common import q8
from restoration_metrics import ImageMetrics

K = int(sys.argv[2]) if len(sys.argv) > 2 else 8
GRID = (0.3, 0.5, 0.8, 1.1, 1.5, 2.0, 2.6, 3.2)
TARGETS = (1.15, 1.25)
TEMPORAL = (0.65, 1.0)


def tiles():
    for scene in qd.SCENES:
        ref = qd._frames(scene, "Enhanced"); sel = qd.picks(scene)
        for u in qd.UPSCALERS:
            inp = qd._frames(scene, u); seqs, rs = [], []
            for k in sel:
                seg, stem = k; prev = [(seg, f"{int(stem) - i:0{len(stem)}d}") for i in range(K, 0, -1)]
                if not all(p in inp for p in prev): continue
                d, r = _img(inp[k]), _img(ref[k]); fr = [_img(inp[p]) for p in prev] + [d]
                for x, y in TILES:
                    sl = (slice(None), slice(y - M, y + T + M), slice(x - M, x + T + M))
                    td, tr = d[sl], r[sl]
                    dy, dx = phase_shift(td, tr)
                    tr = fourier_shift(tr, -dy, -dx).clamp(0, 1)
                    lp = 255 * float((_blur(td[None]) - _blur(tr[None]))[..., M:-M, M:-M].square().mean().sqrt())
                    if abs(dy) <= 1 and abs(dx) <= 1 and lp <= 6:
                        seqs.append(torch.stack([f[sl] for f in fr])); rs.append(tr[:, M:-M, M:-M])
            if seqs: yield f"{scene}_{u}", torch.stack(seqs, 1), torch.stack(rs)  # seq: (K+1, n, 3, H, W)


def run(seq, S, temporal):
    cr.BAND = ng.SHIP_BAND
    if temporal is None: out = cr.spatial(seq[-1], cr.Controls(strength=S))
    else:
        st = [(cr.Controls(strength=S, temporal=temporal), i, 16.7) for i in range(seq.shape[0])]
        out = cr.sequence(list(seq), st)[-1]
    return q8(out[:, :3, M:-M, M:-M].clamp(0, 1))


@torch.inference_mode()
def main(out):
    im = ImageMetrics("cuda", dists=False); res = {}
    for fam, seq, ref in tiles():
        seq, ref = seq.cuda(), ref.cuda(); x = seq[-1][:, :, M:-M, M:-M]
        row = {"tiles": int(ref.shape[0])}
        for name, tp in [("spatial", None)] + [(f"temporal {t}", t) for t in TEMPORAL]:
            g = [float(gmid(x, run(seq, S, tp)).mean()) for S in GRID]
            for t in TARGETS:
                S = float(np.interp(t, g, GRID)); y = run(seq, S, tp)
                row[f"{name} {t}"] = {"S": S, "lpips": float(torch.as_tensor(im.score(y, ref)["lpips"]).float().mean()),
                                      "detail_rmse": float(255 * (band(y) - band(ref)).square().mean().sqrt())}
        for name in [f"temporal {t}" for t in TEMPORAL]:
            for t in TARGETS:
                a, b = row[f"spatial {t}"], row[f"{name} {t}"]
                row[f"rel {name} {t}"] = {"lpips_pct": 100 * (b["lpips"] / a["lpips"] - 1), "d_detail": b["detail_rmse"] - a["detail_rmse"]}
        res[fam] = row
        print(fam, row["tiles"], " | ".join(f"{k[4:]}: {v['lpips_pct']:+.2f}% det {v['d_detail']:+.3f}" for k, v in row.items() if k.startswith("rel ")), flush=True)
    for name in [f"temporal {t}" for t in TEMPORAL]:
        for t in TARGETS:
            print(f"mean {name} g_mid {t}: {np.mean([r[f'rel {name} {t}']['lpips_pct'] for r in res.values()]):+.2f}%")
    json.dump({"K": K, "families": res}, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
