"""GPU output equivalence of an optimization candidate against the production shader (skill section 3).
Renders real 8-bit game frames (FH6 FSR 4 dev crops, Dawnwalker DLSS captures) through gpurun with both shaders in
every tier, adaptive modes 0/1/2, the compute path and the debug views, and reports the max |difference| in 8-bit
codes. usage: python _equiv_gpu.py candidate.fx [out.json] [compute]"""
import json, sys, tempfile
from pathlib import Path
import numpy as np, torch
from acuity_gpu import SHADER, args_for, program
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import RUNNER, run_checked, runner_env


def render(img, shader, fast, compute, adaptive, ctl):
    c, h, w = img.shape
    ps, opts = program(w, h, fast, compute, False, 1, shader, adaptive)
    opts["GPURUN_FLOAT_INPUT"] = "1"
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "in.f32", Path(d) / "out.f32"
        image_file(torch.cat((img, torch.ones_like(img[:1])), 0).unsqueeze(0), src)
        run_checked([RUNNER, ps, src, w, h, out, *args_for(ctl, False)], env=runner_env(opts))
        return np.fromfile(out, dtype="<f4").reshape(h, w, 4)


def frames():
    import fh6_data, dlss_data
    for _, d, _ in fh6_data.load("fh6_dev", 2):
        yield d[0]
    from PIL import Image
    import glob
    for p in sorted(glob.glob(str(dlss_data.ROOT / "dlss" / "*Before.png")))[:2]:
        a = np.asarray(Image.open(p).convert("RGB"), np.float32)[256:1024, 256:1280] / 255
        yield torch.from_numpy(a).permute(2, 0, 1)


if __name__ == "__main__":
    cand = Path(sys.argv[1]).resolve()
    cases = [(f, False, a, Controls()) for f in (0, 1, 2) for a in (0, 1, 2)]
    cases += [(0, True, 1, Controls()), (f, False, 1, Controls(debug=1)) if (f := 0) == 0 else None, (2, False, 1, Controls(debug=2)),
              (0, False, 1, Controls(strength=4.0)), (2, False, 1, Controls(strength=0.0)), (1, False, 1, Controls(preset=3))]
    if len(sys.argv) > 3 and sys.argv[3] == "compute":  # compute path only: HQ/Fast x adaptive 0/1/2 x debug views 0-5
        cases = [(f, True, a, Controls(debug=v)) for f in (0, 1) for a in (0, 1, 2) for v in range(6)]
    res = {}
    for i, img in enumerate(frames()):
        img = (img.clamp(0, 1) * 255).round() / 255
        for f, comp, a, ctl in cases:
            k = f"tier{f} compute{int(comp)} A{a} S{ctl.strength} dbg{ctl.debug} preset{ctl.preset}"
            d = np.abs(render(img, SHADER, f, comp, a, ctl) - render(img, cand, f, comp, a, ctl)).max() * 255
            res[k] = max(res.get(k, 0.0), float(d))
        print("frame", i, flush=True)
    for k, v in res.items(): print(f"{k:45s} max |diff| {v:.6f} codes")
    if len(sys.argv) > 2: Path(sys.argv[2]).write_text(json.dumps(res, indent=1))
