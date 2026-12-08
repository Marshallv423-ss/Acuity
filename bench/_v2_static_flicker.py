"""Static-camera flicker (framework v2 temporal calibration; research/P17_RESEARCH.md). On the QRISP segments whose
engine motion is zero over frames 22-29 (claude_v2_static_scan.json, p99 < 0.05 px), frame-to-frame RMS luma change
(no warp) of the TAAU input, the 1080p reference, and each series over its strength grid; amplification = output / input,
read at matched g_mid 1.15 / 1.25 (last frame vs input). Pixels with input |change| >= 0.03 (lighting) are excluded.
usage: python _v2_static_flicker.py out.json <set> <prefixes...>"""
import json, re, sys
from pathlib import Path
import numpy as np, torch
import ng_sets, p17_sets, v2_sets  # noqa: F401
from qrisp_train_data import SPLITS, LAST, _paths, _png
from _p17m3_engine_mv import taau_frames, DEV
from _p9_pareto import spec_power
from methods import luma
from common import q8

FIRST, TOL = 22, 0.03


@torch.inference_mode()
def main(out, cset, prefixes):
    scan = json.load(open(Path(__file__).parent / "research" / "claude_v2_static_scan.json"))
    cands = {k: v for k, v in ng_sets.SETS[cset]().items() if any(k.startswith(p) for p in prefixes)}
    cals = {}
    for split, (scenes, calf) in SPLITS.items():
        c = json.load(open(Path(__file__).parent / "research" / calf)); cals.update({s: c[s] for s in scenes})
    res = {}
    for scene, segs in scan.items():
        for seg, p99 in segs.items():
            if p99 >= 0.05: continue
            fr = taau_frames(scene, seg, cals[scene], LAST - FIRST + 1); ts = sorted(fr)
            ref = {t: _png(_paths(scene, seg, t)["ref"]).to(DEV) for t in ts}
            L = lambda a: luma(a[None])[0, 0]
            din = {t: L(fr[t]) - L(fr[t - 1]) for t in ts[1:]}
            m = {t: din[t].abs() < TOL for t in ts[1:]}
            rms = lambda d: float(torch.cat([d[t][m[t]] for t in ts[1:]]).square().mean().sqrt())
            e_in = rms(din); e_ref = rms({t: L(ref[t]) - L(ref[t - 1]) for t in ts[1:]})
            pin = spec_power(luma(fr[LAST][None])[:, 0], 0.10, 0.30); rows = {}
            for name, fn in cands.items():
                ys = {t: q8(fn(fr[t][None])[:, :3].clamp(0, 1))[0] for t in ts}
                g = float((spec_power(luma(ys[LAST][None])[:, 0], 0.10, 0.30) / pin).sqrt())
                rows[name] = {"amp": rms({t: L(ys[t]) - L(ys[t - 1]) for t in ts[1:]}) / e_in, "g_mid": g}
            res[f"{scene}/{seg}"] = {"e_in_codes": e_in * 255, "e_ref_codes": e_ref * 255, "ref_over_in": e_ref / e_in, "rows": rows}
            print(f"{scene}/{seg}: input {e_in*255:.3f} codes, reference {e_ref*255:.3f} codes ({e_ref/e_in:.2f}x)", flush=True)
            for tgt in (1.15, 1.25):
                ser = {}
                for n, v in rows.items(): ser.setdefault(re.sub(r" [Ssa][\d.]+$", "", n), []).append(v)
                for s, rr in ser.items():
                    rr = sorted(rr, key=lambda v: v["g_mid"]); gg = [v["g_mid"] for v in rr]
                    if gg[0] <= tgt <= gg[-1]:
                        a = float(np.interp(tgt, gg, [v["amp"] for v in rr])); res[f"{scene}/{seg}"][f"{s} {tgt}"] = a
                        print(f"   {s:8s} g_mid {tgt}: amplification {a:.3f}")
    json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
