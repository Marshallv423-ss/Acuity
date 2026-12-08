"""Framework v2, evidence line 5 (research/P17_RESEARCH.md): temporal-error amplification on QRISP TAAU sequences.
Per scene (qrisp_train + qrisp_train2, same exclusions / duplicate removal), 6 segments spread evenly; TAAU output of
frames 22-29. For consecutive frames, e(t) = f(t) - warp(f(t-1)) along the engine motion vectors (bicubic).
Pixels count when the input's own warped difference is small in luma (|dx| < 0.03: not disoccluded / not lighting change)
and inside the frame. Amplification = RMS(e of output) / RMS(e of input) over counted pixels, per segment.
Each series (P16 = 'P15 HQ', candidates) is read at matched g_mid of the last frame (vs the input frame) by interpolation
over its strength grid. Families = scene; mean over base-scene groups.
usage: python _v2_temporal.py out.json <candidate-set> <series prefixes...>"""
import json, re, sys
from pathlib import Path
import numpy as np, torch
import ng_sets, p17_sets, v2_sets  # noqa: F401  (registers the P17 and v2 sets)
import qrisp_train_data as qt
from qrisp_train_data import SPLITS, GROUPS, LAST
from _p17m3_engine_mv import taau_frames, mv_hr, sample, DEV
from _p9_pareto import spec_power
from methods import luma
from common import q8

FIRST, NSEG, TOL, TARGETS = 22, 6, 0.03, (1.15, 1.25)


def grid(scene, seg, t, cal, H, W):
    yy, xx = torch.meshgrid(torch.arange(H, device=DEV, dtype=torch.float32), torch.arange(W, device=DEV, dtype=torch.float32), indexing="ij")
    my, mx = mv_hr(scene, seg, t, cal, H, W)
    X, Y = xx - mx, yy - my
    return X, Y, (X >= 0) & (X <= W - 1) & (Y >= 0) & (Y <= H - 1)


@torch.inference_mode()
def main(out, cset, prefixes):
    cands = {k: v for k, v in ng_sets.SETS[cset]().items() if any(k.startswith(p) for p in prefixes)}
    res = {}
    for split in ("qrisp_train", "qrisp_train2"):
        scenes, calf = SPLITS[split]
        cal = json.load(open(Path(__file__).parent / "research" / calf))
        dup = qt.duplicates(split) if split != "qrisp_train" else {}
        for scene in scenes:
            if split != "qrisp_train":
                j = cal[scene]["jitter"]
                if not (0.35 <= abs(j["kx_phase"]) <= 0.75 and 0.35 <= abs(j["ky_phase"]) <= 0.75): continue
            segs = [g for g in qt.segments(scene) if g not in dup.get(scene, {})]
            picks = sorted({segs[int(round(i * (len(segs) - 1) / max(NSEG - 1, 1)))] for i in range(NSEG)})
            for seg in picks:
                fr = taau_frames(scene, seg, cal[scene], LAST - FIRST + 1)
                ts = sorted(fr)
                H, W = fr[LAST].shape[-2:]
                grids = {t: grid(scene, seg, t, cal[scene], H, W) for t in ts[1:]}
                masks, ein = {}, {}
                for t in ts[1:]:
                    X, Y, ok = grids[t]; wx = sample(fr[t - 1], X, Y)
                    d = luma((fr[t] - wx)[None])[0, 0]
                    masks[t] = ok & (d.abs() < TOL); ein[t] = d
                e_in = float(torch.cat([ein[t][masks[t]] for t in ts[1:]]).square().mean().sqrt())
                lx = luma(fr[LAST][None])[:, 0]; pin = spec_power(lx, 0.10, 0.30)
                row = {}
                for name, fn in cands.items():
                    ys = {t: q8(fn(fr[t][None])[:, :3].clamp(0, 1))[0] for t in ts}
                    e = []
                    for t in ts[1:]:
                        wy = sample(ys[t - 1], grids[t][0], grids[t][1])
                        e.append(luma((ys[t] - wy)[None])[0, 0][masks[t]])
                    g = float((spec_power(luma(ys[LAST][None])[:, 0], 0.10, 0.30) / pin).sqrt())
                    row[name] = {"amp": float(torch.cat(e).square().mean().sqrt()) / e_in, "g_mid": g}
                res.setdefault(scene, {})[seg] = {"e_in": e_in, "frac_counted": float(np.mean([float(masks[t].float().mean()) for t in ts[1:]])), "rows": row}
                print(scene, seg, f"e_in {e_in * 255:.2f} codes", flush=True)
            json.dump(res, open(out, "w"), indent=0)
    # matched read-out
    summ = {}
    for t in TARGETS:
        fam = {}
        for scene, segs in res.items():
            for seg, r in segs.items():
                ser = {}
                for name, v in r["rows"].items():
                    ser.setdefault(re.sub(r" [Ssa][\d.]+$", "", name), []).append(v)
                vals = {}
                for s, rr in ser.items():
                    rr = sorted(rr, key=lambda v: v["g_mid"]); g = [v["g_mid"] for v in rr]
                    if g[0] - 1e-3 <= t <= g[-1] + 1e-3: vals[s] = float(np.interp(t, g, [v["amp"] for v in rr]))
                for s, v in vals.items(): fam.setdefault(s, {}).setdefault(scene, []).append(v)
        for s, byscene in fam.items():
            grp = {}
            for sc, v in byscene.items(): grp.setdefault(GROUPS.get(sc, sc), []).append(float(np.mean(v)))
            summ[f"{s} {t}"] = {"amp": float(np.mean([np.mean(v) for v in grp.values()])), "per_scene": {sc: float(np.mean(v)) for sc, v in byscene.items()}}
            print(f"{s:10s} g_mid {t}: amplification {summ[f'{s} {t}']['amp']:.4f}")
    json.dump({"segments": res, "summary": summ}, open(out, "w"), indent=0)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
