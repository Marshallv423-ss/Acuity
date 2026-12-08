"""P19: the competitor temporal line on static-camera content. The v2 line (_v2_temporal.py, moving segments warped along
engine motion) cannot tell shimmer from restored detail: the 1080p reference itself moves 5.8x more than the TAAU input
there (P17_RESEARCH, calibration). On the 3 still QRISP segments (_th_eval) the camera does not move, so frame-to-frame
change of the output is shimmer, apart from what the reference itself does (its row is the calibration).
Per segment: e_in = RMS luma difference of consecutive TAAU frames 22-29 (pixels with |d| < TOL); amp = the same for the
output / e_in; g_mid of frame 29 vs the input; each series interpolated to g_mid 1.15 / 1.25, mean over segments.
Series: competitors and P17 HQ from set cmp (as _v2_temporal), Acuity production compute (no history) and temporal
(Stability 0.65, history from TAAU frame 8, as _p18_temporal), the 1080p reference (not matched; its own amp).
usage: python _p19_cmp_still.py out.json"""
import json, re, sys
from pathlib import Path
import numpy as np, torch
import ng_sets, p17_sets, v2_sets  # noqa: F401
from _v2_temporal import TOL, TARGETS
from _th_eval import segments, FIRST, GRID
from _p18_temporal import run, START
from _p17m3_engine_mv import taau_frames, DEV
from qrisp_train_data import SPLITS, LAST, _paths, _png
from _p9_pareto import spec_power
from methods import luma
from common import q8

SHADER = (Path(__file__).resolve().parent.parent / "Acuity.fx").resolve()
PREFIXES = ("P17 HQ", "ReShade CAS", "LumaSharpen", "AdaptiveSharpen")


@torch.inference_mode()
def main(out):
    cals = {}
    for split, (scenes, calf) in SPLITS.items():
        c = json.load(open(Path(__file__).parent / "research" / calf)); cals.update({s: c[s] for s in scenes})
    cands = {k: v for k, v in ng_sets.SETS["cmp"]().items() if k.startswith(PREFIXES)}
    L = lambda a: luma(a[None])[0, 0]
    res = {}
    for scene, seg in segments("still"):
        fr = taau_frames(scene, seg, cals[scene], LAST - START + 1)
        ts = [t for t in sorted(fr) if t >= FIRST]
        d_in = {t: L(fr[t]) - L(fr[t - 1]) for t in ts[1:]}
        msk = {t: d_in[t].abs() < TOL for t in ts[1:]}
        rms = lambda d: float(torch.cat([d[t][msk[t]] for t in ts[1:]]).square().mean().sqrt())
        e_in = rms(d_in)
        pin = spec_power(luma(fr[LAST][None])[:, 0], 0.10, 0.30)

        def score(ys):
            return {"amp": rms({t: L(ys[t]) - L(ys[t - 1]) for t in ts[1:]}) / e_in,
                    "g_mid": float((spec_power(luma(ys[LAST][None])[:, 0], 0.10, 0.30) / pin).sqrt())}
        rows = {}
        for name, fn in cands.items():
            rows[name] = score({t: q8(fn(fr[t][None])[:, :3].clamp(0, 1))[0] for t in ts})
        for S in GRID:
            rows[f"Acuity CS S{S}"] = score(run((SHADER, True, False, 0.65), fr, S))
            rows[f"Acuity T S{S}"] = score(run((SHADER, True, True, 0.65), fr, S))
        ref = {t: _png(_paths(scene, seg, t)["ref"]).to(DEV) for t in ts}
        rows["reference"] = score(ref)
        res[f"{scene}/{seg}"] = {"e_in_codes": e_in * 255, "rows": rows}
        print(scene, seg, f"e_in {e_in * 255:.3f} codes, reference amp {rows['reference']['amp']:.3f}", flush=True)
        json.dump({"segments": res}, open(out, "w"), indent=0)
    summ = {}
    for target in TARGETS:
        vals = {}
        for key, r in res.items():
            ser = {}
            for name, v in r["rows"].items():
                if name != "reference": ser.setdefault(re.sub(r" [Ssa][\d.]+$", "", name), []).append(v)
            for s, rr in ser.items():
                rr = sorted(rr, key=lambda v: v["g_mid"]); g = [v["g_mid"] for v in rr]
                vals.setdefault(s, []).append(float(np.interp(target, g, [v["amp"] for v in rr])) if g[0] - 1e-3 <= target <= g[-1] + 1e-3 else None)
        for s, v in vals.items():
            ok = [x for x in v if x is not None]
            summ[f"{s} {target}"] = {"amp": float(np.mean(ok)) if ok else None, "reached": len(ok), "segments": len(v)}
            print(f"{s:16s} g_mid {target}: amp {summ[f'{s} {target}']['amp']}  ({len(ok)}/{len(v)} segments)")
    summ["reference"] = {"amp": float(np.mean([r["rows"]["reference"]["amp"] for r in res.values()])),
                         "g_mid": float(np.mean([r["rows"]["reference"]["g_mid"] for r in res.values()]))}
    print("reference", summ["reference"])
    json.dump({"segments": res, "summary": summ}, open(out, "w"), indent=0)


if __name__ == "__main__":
    main(sys.argv[1])
