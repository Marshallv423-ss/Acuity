"""P18 criteria 4 and 6 (research/P18_RESEARCH.md): the real shaders on QRISP TAAU sequences (the P17 temporal-line
segments of _th_eval.py), rendered through gpurun as frame sequences. Series: P16 / P17 spatial (pixel path), P17 T
(P17 with ACUITY_TEMPORAL=1, i.e. P16's HQ temporal correction), P18 CS (compute, no history), P18 T (P18 temporal),
P18 T1 (Temporal stability 1.0). History runs from TAAU frame 8 at 60 fps; measurements on frames 22-29.
Per segment and strength: g_mid (frame 29 vs input), luma flicker amplification (still: unwarped; moving: warped along
engine motion), colour-difference amplification (same pairs and mask), frame-29 LPIPS / DISTS vs the 1080p reference,
mean |series - P17 spatial| (codes, frame 29).
usage: python _p18_temporal.py out.json still|moving [p18.fx]   (resumes from out.json)"""
import json, struct, sys, tempfile
from pathlib import Path
import numpy as np, torch
from acuity_gpu import args_for, program
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import run_checked, runner_env
from _th_eval import segments, START, FIRST, GRID
from _p18_consistency import RUNNER, P16, P17
import qrisp_train_data as qt
from qrisp_train_data import SPLITS, LAST, _paths, _png
from _p17m3_engine_mv import taau_frames, sample, DEV
from _v2_temporal import grid, TOL
from _p9_pareto import spec_power
from restoration_metrics import ImageMetrics
from methods import luma
from common import q8

MS = 16.7
P18 = Path(__file__).resolve().parent / "experimental" / "AcuityP18.fx"


def series(p18):
    import os
    if os.environ.get("P18_VARIANT"):  # A/B of a temporal variant: P17 spatial (base), P17 T, variant T (P18 T: main run)
        v = Path(os.environ["P18_VARIANT"]).resolve()
        return {"P17": (P17, False, False, 0.65), "P17 T": (P17, True, True, 0.65), f"{v.stem} T": (v, True, True, 0.65)}
    return {"P16": (P16, False, False, 0.65), "P17": (P17, False, False, 0.65), "P17 T": (P17, True, True, 0.65),
            "P18 CS": (p18, True, False, 0.65), "P18 T": (p18, True, True, 0.65), "P18 T1": (p18, True, True, 1.0)}


def words(args):
    return b"".join(struct.pack("<i", int(a[1:])) if isinstance(a, str) and a.startswith("i") else struct.pack("<f", float(a))
                    for a in args).ljust(64, bytes(1))


@torch.inference_mode()
def run(spec, frames, S):
    """frames: dict t -> [3,H,W]; the whole sequence in one gpurun launch (history persists between frames)."""
    shader, compute, temporal, stab = spec
    ts = sorted(frames) if temporal else [t for t in sorted(frames) if t >= FIRST]
    x = torch.stack([frames[t] for t in ts]); n, _, h, w = x.shape
    ps, opts = program(w, h, False, compute, temporal, 1, shader, 1)
    ctl = Controls(strength=S, temporal=stab)
    with tempfile.TemporaryDirectory() as d:
        src, out, upd = Path(d) / "in.f32", Path(d) / "out.f32", Path(d) / "cb.bin"
        image_file(x, src)
        upd.write_bytes(b"".join(words(args_for(ctl, temporal, frame=t, ms=MS)) for t in ts))
        opts.update(GPURUN_FLOAT_INPUT="1", GPURUN_FRAMES=str(n), GPURUN_CB_UPDATES=str(upd))
        run_checked([RUNNER, ps, src, w, h, out, *args_for(ctl, temporal, frame=ts[0], ms=MS)], env=runner_env(opts))
        y = torch.from_numpy(np.fromfile(out, dtype="<f4").reshape(n, h, w, 4)).permute(0, 3, 1, 2)[:, :3].to(DEV)
    return {t: q8(y[i].clamp(0, 1)[None])[0] for i, t in enumerate(ts) if t >= FIRST}


@torch.inference_mode()
def main(out, kind, p18):
    cals = {}
    for split, (scenes, calf) in SPLITS.items():
        c = json.load(open(Path(__file__).parent / "research" / calf)); cals.update({s: c[s] for s in scenes})
    res = json.load(open(out)) if Path(out).exists() else {}
    m = ImageMetrics("cuda", dists=True)
    L = lambda a: luma(a[None])[0, 0]
    C = lambda a: a - luma(a[None])[0]  # colour differences RGB - luma
    SER = series(p18)
    # moving: every 5th of the 60 segments (12, covering every scene) to keep the run near 1.5 h; still: all 3
    for scene, seg in list(segments(kind))[::5 if kind == "moving" else 1]:
        key = f"{scene}/{seg}"
        if key in res: continue
        fr = taau_frames(scene, seg, cals[scene], LAST - START + 1); ts = [t for t in sorted(fr) if t >= FIRST]
        H, W = fr[LAST].shape[-2:]
        ref = _png(_paths(scene, seg, LAST)["ref"]).to(DEV)[None]
        if kind == "still":
            pairs = {t: (lambda a, t=t: a[t - 1]) for t in ts[1:]}
        else:
            grids = {t: grid(scene, seg, t, cals[scene], H, W) for t in ts[1:]}
            pairs = {t: (lambda a, t=t: sample(a[t - 1], grids[t][0], grids[t][1])) for t in ts[1:]}
        din = {t: L(fr[t]) - L(pairs[t](fr)) for t in ts[1:]}
        msk = {t: din[t].abs() < TOL for t in ts[1:]}
        if kind != "still":
            for t in ts[1:]: msk[t] &= grids[t][2]
        import os
        if os.environ.get("P18_EDGEMASK"):  # P20 H17: only pixels within 1 px of a high-contrast edge of the input
            thr = float(os.environ["P18_EDGEMASK"])
            for t in ts[1:]:
                Lt = L(fr[t]); gx = torch.zeros_like(Lt); gy = torch.zeros_like(Lt)
                gx[:, 1:-1] = 0.5 * (Lt[:, 2:] - Lt[:, :-2]); gy[1:-1] = 0.5 * (Lt[2:] - Lt[:-2])
                e = ((gx * gx + gy * gy).sqrt() > thr).float()[None, None]
                msk[t] &= torch.nn.functional.max_pool2d(e, 3, 1, 1)[0, 0] > 0.5
            print(key, "edge-mask fraction", float(msk[ts[-1]].float().mean()), flush=True)
        rms = lambda d: float(torch.cat([d[t][msk[t]] for t in ts[1:]]).square().mean().sqrt())
        rmsc = lambda d: float(torch.cat([d[t][:, msk[t]].flatten() for t in ts[1:]]).square().mean().sqrt())
        e_in = rms(din); c_in = rmsc({t: C(fr[t]) - C(pairs[t](fr)) for t in ts[1:]})
        pin = spec_power(luma(fr[LAST][None])[:, 0], 0.10, 0.30)
        base = {}; rows = {}
        for name, spec in SER.items():
            for S in GRID:
                ys = run(spec, fr, S)
                if name == "P17": base[S] = ys[LAST]
                sc = m.score(ys[LAST][None], ref)
                rows[f"{name} S{S}"] = {
                    "g_mid": float((spec_power(luma(ys[LAST][None])[:, 0], 0.10, 0.30) / pin).sqrt()),
                    "amp": rms({t: L(ys[t]) - L(pairs[t](ys)) for t in ts[1:]}) / e_in,
                    "camp": rmsc({t: C(ys[t]) - C(pairs[t](ys)) for t in ts[1:]}) / max(c_in, 1e-6),
                    "lpips": float(torch.as_tensor(sc["lpips"]).float().mean()), "dists": float(torch.as_tensor(sc["dists"]).float().mean()),
                    "dev_p17": float((ys[LAST] - base[S]).abs().mean()) * 255 if S in base else None}
        res[key] = {"e_in_codes": e_in * 255, "c_in_codes": c_in * 255, "rows": rows}
        r08 = {n: rows[f"{n} S0.8"] for n in SER}
        print(key, f"e_in {e_in * 255:.2f}", " ".join(f"{n}:amp {v['amp']:.3f} camp {v['camp']:.3f} lp {v['lpips']:.4f}" for n, v in r08.items()), flush=True)
        json.dump(res, open(out, "w"), indent=0)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], Path(sys.argv[3] if len(sys.argv) > 3 else P18).resolve())
