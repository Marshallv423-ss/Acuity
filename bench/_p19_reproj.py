"""P19 H4 oracle: how much would perfect motion-compensated history reprojection give? QRISP moving segments (the 12
of _p18_temporal.py), TAAU input. The oracle sequence warps every frame t into the last frame's coordinates with the
engine motion vectors (maps composed from t+1 .. LAST, one bicubic resample per frame), so a static-pixel history is a
perfectly reprojected one; the last frame is unchanged. Shader: production Acuity.fx, temporal (Stability 0.65) and
compute (no history) at Strength 0.8 and 2.0.
Per segment and Strength:
  real:   amp(T) / amp(CS) on the original sequence (frame differences warped along engine motion, as _p18_temporal)
  oracle: amp(T) / amp(CS) on the aligned sequence (plain frame differences; same TOL mask on the aligned input)
  lpips / dists of the last frame vs the 1080p reference: CS, T (real), T (oracle)
Still segments give the static reference: amp(T) / amp(CS) there is what a static history achieves.
usage: python _p19_reproj.py out.json"""
import json, sys
from pathlib import Path
import torch
import torch.nn.functional as F
from _p18_temporal import run, MS
from _th_eval import segments, FIRST
from _v2_temporal import grid, TOL
from _p17m3_engine_mv import taau_frames, sample, DEV
from qrisp_train_data import SPLITS, LAST, _paths, _png
from restoration_metrics import ImageMetrics
from methods import luma

SHADER = (Path(__file__).resolve().parent.parent / "Acuity.fx").resolve()


def field(f, X, Y):
    return sample(f[None], X, Y)[0]


@torch.inference_mode()
def aligned(fr, scene, seg, cal):
    H, W = fr[LAST].shape[-2:]
    out, valid = {LAST: fr[LAST]}, {LAST: torch.ones(H, W, dtype=torch.bool, device=DEV)}
    Xc = Yc = None
    for t in range(LAST - 1, min(fr) - 1, -1):
        X, Y, v = grid(scene, seg, t + 1, cal, H, W)  # frame t+1 pixel -> frame t position
        if Xc is None: Xc, Yc, ok = X, Y, v.clone()
        else:
            # compose: LAST -> t+1 position (Xc, Yc), then t+1 -> t via the field sampled there
            Xn, Yn, vn = field(X, Xc, Yc), field(Y, Xc, Yc), field(v.float(), Xc, Yc) > 0.999
            Xc, Yc, ok = Xn, Yn, ok & vn
        ok = ok & (Xc >= 0) & (Xc <= W - 1) & (Yc >= 0) & (Yc <= H - 1)
        out[t] = sample(fr[t], Xc, Yc).clamp(0, 1); valid[t] = ok.clone()
    return out, valid


@torch.inference_mode()
def main(out):
    cals = {}
    for split, (scenes, calf) in SPLITS.items():
        c = json.load(open(Path(__file__).parent / "research" / calf)); cals.update({s: c[s] for s in scenes})
    res = json.load(open(out)) if Path(out).exists() else {}
    m = ImageMetrics("cuda", dists=True)
    L = lambda a: luma(a[None])[0, 0]
    T, CS = (SHADER, True, True, 0.65), (SHADER, True, False, 0.65)
    for kind in ("still", "moving"):
        for scene, seg in list(segments(kind))[::5 if kind == "moving" else 1]:
            key = f"{kind} {scene}/{seg}"
            if key in res: continue
            fr = taau_frames(scene, seg, cals[scene], LAST - 8 + 1)
            ts = [t for t in sorted(fr) if t >= FIRST]
            H, W = fr[LAST].shape[-2:]
            ref = _png(_paths(scene, seg, LAST)["ref"]).to(DEV)[None]
            if kind == "still":
                pairs = {t: (lambda a, t=t: a[t - 1]) for t in ts[1:]}; gm = {t: True for t in ts[1:]}
            else:
                grids = {t: grid(scene, seg, t, cals[scene], H, W) for t in ts[1:]}
                pairs = {t: (lambda a, t=t: sample(a[t - 1], grids[t][0], grids[t][1])) for t in ts[1:]}; gm = {t: grids[t][2] for t in ts[1:]}

            def amp(src, ys, pr, extra):
                d_in = {t: L(src[t]) - L(pr[t](src)) for t in ts[1:]}
                msk = {t: (d_in[t].abs() < TOL) & extra[t] for t in ts[1:]}
                rms = lambda d: float(torch.cat([d[t][msk[t]] for t in ts[1:]]).square().mean().sqrt())
                return rms({t: L(ys[t]) - L(pr[t](ys)) for t in ts[1:]}) / rms(d_in)
            row = {}
            if kind == "moving":
                al, va = aligned(fr, scene, seg, cals[scene])
                apairs = {t: (lambda a, t=t: a[t - 1]) for t in ts[1:]}
                aval = {t: va[t] & va[t - 1] for t in ts[1:]}
            for S in (0.8, 2.0):
                yt, yc = run(T, fr, S), run(CS, fr, S)
                r = {"real_T_over_CS": amp(fr, yt, pairs, gm) / amp(fr, yc, pairs, gm),
                     "lpips_CS": float(torch.as_tensor(m.score(yc[LAST][None], ref)["lpips"]).mean()),
                     "lpips_T": float(torch.as_tensor(m.score(yt[LAST][None], ref)["lpips"]).mean()),
                     "dists_CS": float(torch.as_tensor(m.score(yc[LAST][None], ref)["dists"]).mean()),
                     "dists_T": float(torch.as_tensor(m.score(yt[LAST][None], ref)["dists"]).mean())}
                if kind == "moving":
                    ot, oc = run(T, al, S), run(CS, al, S)
                    r.update({"oracle_T_over_CS": amp(al, ot, apairs, aval) / amp(al, oc, apairs, aval),
                              "oracle_valid_fraction": float(torch.stack([aval[t] for t in ts[1:]]).float().mean()),
                              "lpips_T_oracle": float(torch.as_tensor(m.score(ot[LAST][None], ref)["lpips"]).mean()),
                              "dists_T_oracle": float(torch.as_tensor(m.score(ot[LAST][None], ref)["dists"]).mean())})
                row[f"S{S}"] = r
            res[key] = row
            print(key, json.dumps({k: {a: round(b, 4) for a, b in v.items()} for k, v in row.items()}), flush=True)
            json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
