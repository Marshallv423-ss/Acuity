"""P18 criterion 7 (research/P18_RESEARCH.md): correctness of the compute and temporal paths.
 - sizes (131x97, 1x17, 17x1, 333x177) x colour spaces 1-4 x controls: P18 compute vs P18 pixel path, beside P16's
   own compute-vs-pixel difference; Strength 0 gives the input exactly (compute and temporal);
 - non-finite input (scRGB, space 2): NaN, +Inf, -Inf and 6e4 pixels in frame 0 of a 6-frame temporal sequence:
   non-finite output pixels (frame 0, and frames 1-5 after the bad pixels are gone) for P16 T, P17 T, P18 compute, P18 T.
usage: python _p18_correct.py out.json [p18.fx]"""
import json, sys, tempfile
from pathlib import Path
import numpy as np, torch
from acuity_gpu import args_for, program
from candidate_gpu import image_file, calibration_inputs, encode_hdr
from candidate_ref import Controls
from native_baselines import run_checked, runner_env
from _p18_consistency import RUNNER, P16, P17
from _p18_temporal import words, MS

ROOT = Path(__file__).resolve().parent


def run(x, shader, compute, temporal, space, ctl):
    """x: [n,4,h,w]; n > 1 only with temporal. Returns [n,h,w,4]."""
    n, _, h, w = x.shape
    ps, opts = program(w, h, False, compute, temporal, space, shader, 1)
    with tempfile.TemporaryDirectory() as d:
        src, out, upd = Path(d) / "in.f32", Path(d) / "out.f32", Path(d) / "cb.bin"
        image_file(x, src)
        opts["GPURUN_FLOAT_INPUT"] = "1"
        if n > 1:
            upd.write_bytes(b"".join(words(args_for(ctl, temporal, frame=t, ms=MS)) for t in range(n)))
            opts.update(GPURUN_FRAMES=str(n), GPURUN_CB_UPDATES=str(upd))
        run_checked([RUNNER, ps, src, w, h, out, *args_for(ctl, temporal, frame=0, ms=MS)], env=runner_env(opts))
        return np.fromfile(out, dtype="<f4").reshape(n, h, w, 4)


def encode(img, space):
    img = img.clone()
    if space == 2: img[:, :3] = 20 * img[:, :3] - 4
    elif space in (3, 4): img[:, :3] = encode_hdr(img[:, :3].pow(3) * 0.22, space)
    return img


def main(out, p18):
    res = {"consistency": [], "identity": [], "nonfinite": {}}
    ctls = {"S0.8": Controls(), "S2.4": Controls(strength=2.4), "S4.0": Controls(strength=4.0), "preset4": Controls(preset=4),
            "dbg5": Controls(strength=2.4, debug=5)}
    for w, h in ((131, 97), (1, 17), (17, 1), (333, 177)):
        base = calibration_inputs(w, h)[1].cpu()
        for space in (1, 2, 3, 4):
            img = encode(base, space)
            for cname, ctl in ctls.items():
                r = {"size": f"{w}x{h}", "space": space, "control": cname}
                for name, sh in (("P18", p18), ("P16", P16)):
                    a = run(img, sh, True, False, space, ctl)[0, ..., :3]; b = run(img, sh, False, False, space, ctl)[0, ..., :3]
                    r[f"{name} CS-PS max"] = float(np.abs(a - b).max()); r[f"{name} CS finite"] = bool(np.isfinite(a).all())
                r["P18 PS-P17 PS max"] = float(np.abs(run(img, p18, False, False, space, ctl)[0, ..., :3] - run(img, P17, False, False, space, ctl)[0, ..., :3]).max())
                res["consistency"].append(r)
            x = img.cpu().numpy()[0].transpose(1, 2, 0)[..., :3]
            for temporal in (False, True):
                y = run(img, p18, True, temporal, space, Controls(strength=0.0))[0, ..., :3]
                res["identity"].append({"size": f"{w}x{h}", "space": space, "temporal": temporal, "max": float(np.abs(y - x).max())})
            print(f"{w}x{h} space {space}:", " ".join(f"{r['control']} P18 {r['P18 CS-PS max']:.2e} P16 {r['P16 CS-PS max']:.2e} P17eq {r['P18 PS-P17 PS max']:.1e}"
                                                     for r in res["consistency"][-len(ctls):]), flush=True)
    # non-finite input, scRGB
    w, h = 131, 97
    img = encode(calibration_inputs(w, h)[1].cpu(), 2)
    seq = img.repeat(6, 1, 1, 1)
    bad = [(10, 10, float("nan")), (40, 50, float("inf")), (70, 20, -float("inf")), (90, 60, 6e4)]
    for y, x, v in bad: seq[0, :3, y, x] = v
    for name, sh, compute, temporal in (("P16 T", P16, True, True), ("P17 T", P17, True, True), ("P17 PS", P17, False, False),
                                        ("P18 CS", p18, True, False), ("P18 T", p18, True, True)):
        o = run(seq if temporal else seq[:1], sh, compute, temporal, 2, Controls(strength=2.4))[..., :3]
        nf = ~np.isfinite(o).all(-1)
        res["nonfinite"][name] = {"frame0_nonfinite_px": int(nf[0].sum()), "later_nonfinite_px": int(nf[1:].sum()) if temporal else None}
        print(name, res["nonfinite"][name], flush=True)
    res["identity_max"] = max(r["max"] for r in res["identity"])
    print("identity max", res["identity_max"])
    Path(out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "experimental" / "AcuityP18.fx").resolve())
