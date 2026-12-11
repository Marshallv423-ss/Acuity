"""P20: compute vs pixel path and temporal (Stability 0) vs compute, per colour space, candidate against P19's own
differences. Real 8-bit frames (_equiv_gpu.frames), encoded to each space as _p20_hdr.py does. Max / mean |diff| in
8-bit codes after decoding to sRGB.
usage: python _p20_consistency.py out.json candidate.fx p19.fx"""
import json, sys, tempfile
from pathlib import Path
import numpy as np, torch
from acuity_gpu import args_for, program
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import run_checked, runner_env
from _equiv_gpu import frames
from _p18_consistency import RUNNER
import _p20_hdr as H
import os
BLUR = os.environ.get('P20_BLUR') == '1'  # 1: blur the frames first

def render(img, shader, compute, ctl, space, temporal=False):
    c, h, w = img.shape
    ps, opts = program(w, h, False, compute, temporal, space, shader, 1)
    opts["GPURUN_FLOAT_INPUT"] = "1"
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "in.f32", Path(d) / "out.f32"
        image_file(torch.cat((img, torch.ones_like(img[:1])), 0).unsqueeze(0), src)
        run_checked([RUNNER, ps, src, w, h, out, *args_for(ctl, temporal)], env=runner_env(opts))
        y = torch.from_numpy(np.fromfile(out, dtype="<f4").reshape(h, w, 4)).permute(2, 0, 1)[:3].cuda()
    y = torch.nan_to_num(y, 0, 0, 0)
    return (H.from_space(y, space) if space != 1 else y).clamp(0, 1) * 255

def main(out, cand, p19):
    cand, p19 = Path(cand).resolve(), Path(p19).resolve(); res = {}
    for i, img in enumerate(frames()):
        img = img.clamp(0, 1).cuda()
        if BLUR:  # Gaussian sigma 1.4 (separable, 9 taps), so regional softness turns the chroma term on
            k = torch.exp(-torch.arange(-4, 5, device='cuda', dtype=torch.float32) ** 2 / (2 * 1.4 ** 2)); k = k / k.sum()
            x4 = torch.nn.functional.pad(img[:, None], (4, 4, 4, 4), mode='replicate')
            img = torch.nn.functional.conv2d(torch.nn.functional.conv2d(x4, k.view(1, 1, 1, 9)), k.view(1, 1, 9, 1))[:, 0]
        img = (img * 255).round() / 255
        for space in (1, 2, 3, 4):
            x = H.to_space(img, space) if space != 1 else img
            for S in (0.8, 2.4):
                ctl = Controls(strength=S)
                for name, sh in (("P20", cand), ("P19", p19)):
                    ps, cs = render(x, sh, False, ctl, space), render(x, sh, True, ctl, space)
                    t0 = render(x, sh, True, Controls(strength=S, temporal=0.0), space, temporal=True)
                    for k, d in ((f"{name} CS vs PS", (cs - ps).abs()), (f"{name} T(stab 0) vs CS", (t0 - cs).abs())):
                        r = res.setdefault(f"space {space} S{S} | {k}", {"max": 0.0, "mean": []})
                        r["max"] = max(r["max"], float(d.max())); r["mean"].append(float(d.mean()))
        print("frame", i, flush=True)
    res = {k: {"max": v["max"], "mean": float(np.mean(v["mean"]))} for k, v in res.items()}
    for k, v in res.items(): print(f"{k:42s} max {v['max']:.4f} mean {v['mean']:.5f}")
    Path(out).write_text(json.dumps(res, indent=1))

if __name__ == "__main__":
    main(*sys.argv[1:4])
