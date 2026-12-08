"""P18 criteria 1-3 (research/P18_RESEARCH.md): pixel path vs P17, compute path vs pixel path (against P16's own
compute-vs-pixel difference), temporal with Stability 0 vs compute spatial, and ACUITY_TANGENT=0 vs P16 on the
compute path. Real 8-bit frames (_equiv_gpu.frames: FH6 FSR 4 dev crops, Dawnwalker DLSS captures).
usage: python _p18_consistency.py out.json [p18.fx]"""
import json, sys, tempfile
from pathlib import Path
import numpy as np, torch
from acuity_gpu import args_for, program
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import run_checked, runner_env
from _equiv_gpu import frames

ROOT = Path(__file__).resolve().parent
RUNNER = ROOT / "gpu" / "gpurun_p18.exe"  # P18 harness (pre-pass on the compute path); same as gpurun.exe otherwise
P16, P17 = ROOT / "baselines" / "AcuityP16.fx", ROOT / "baselines" / "AcuityP17.fx"


def render(img, shader, compute, ctl, temporal=False, adaptive=1, defines=()):
    c, h, w = img.shape
    if defines:  # prefix defines (e.g. ACUITY_TANGENT=0) into a copy of the shader
        # own file stem: compile_fx is lru_cached by path and writes research/native/<stem>_..., so a same-named copy
        # would overwrite the generated HLSL of the undefined shader and later cache hits would run this variant
        d = Path(tempfile.mkdtemp()); src = d / (Path(shader).stem + "_" + "_".join(defines).replace("=", "") + ".fx")
        src.write_text("".join(f"#define {x.replace('=', ' ')}\n" for x in defines) + Path(shader).read_text(encoding="utf-8"), encoding="utf-8")
        shader = src
    ps, opts = program(w, h, False, compute, temporal, 1, shader, adaptive)
    opts["GPURUN_FLOAT_INPUT"] = "1"
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "in.f32", Path(d) / "out.f32"
        image_file(torch.cat((img, torch.ones_like(img[:1])), 0).unsqueeze(0), src)
        run_checked([RUNNER, ps, src, w, h, out, *args_for(ctl, temporal)], env=runner_env(opts))
        return np.fromfile(out, dtype="<f4").reshape(h, w, 4)


def stat(a, b):
    d = np.abs(a[..., :3] - b[..., :3]) * 255
    return {"max": float(d.max()), "mean": float(d.mean()), "p_over_0.5": float((d > 0.5).mean())}


def main(out, p18):
    res = {}
    ctls = {"S0.8": Controls(), "S1.6": Controls(strength=1.6), "S2.4": Controls(strength=2.4), "S4.0": Controls(strength=4.0),
            "S0": Controls(strength=0.0), "dbg1": Controls(debug=1), "preset3": Controls(preset=3)}
    for i, img in enumerate(frames()):
        img = (img.clamp(0, 1) * 255).round() / 255
        for name, ctl in ctls.items():
            rows = {
                "P18 PS vs P17 PS": stat(render(img, p18, False, ctl), render(img, P17, False, ctl)),
                "P18 CS vs P18 PS": stat(render(img, p18, True, ctl), render(img, p18, False, ctl)),
                "P16 CS vs P16 PS": stat(render(img, P16, True, ctl), render(img, P16, False, ctl)),
                "P18 CS T0 vs P16 CS": stat(render(img, p18, True, ctl, defines=("ACUITY_TANGENT=0",)), render(img, P16, True, ctl)),
                "P18 temporal T0 vs P16 temporal": stat(render(img, p18, True, ctl, temporal=True, defines=("ACUITY_TANGENT=0",)), render(img, P16, True, ctl, temporal=True)),
                "P18 temporal Stab0 vs P18 CS":stat(render(img, p18, True, Controls(**{**ctl.__dict__, "temporal": 0.0}), temporal=True), render(img, p18, True, ctl)),
            }
            if name == "S0":
                rows["P18 CS S0 vs input"] = stat(render(img, p18, True, ctl), img.permute(1, 2, 0).numpy())
            for k, v in rows.items():
                r = res.setdefault(f"{name} | {k}", {"max": 0.0, "mean": [], "p_over_0.5": []})
                r["max"] = max(r["max"], v["max"]); r["mean"].append(v["mean"]); r["p_over_0.5"].append(v["p_over_0.5"])
        print("frame", i, flush=True)
    res = {k: {"max": v["max"], "mean": float(np.mean(v["mean"])), "p_over_0.5": float(np.mean(v["p_over_0.5"]))} for k, v in res.items()}
    for k, v in res.items(): print(f"{k:45s} max {v['max']:.4f} mean {v['mean']:.5f} >0.5 {v['p_over_0.5']:.2e}")
    Path(out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "experimental" / "AcuityP18.fx").resolve())
