"""P21 efficiency: compute workgroup edge (_ACUITY_GROUP 8 / 16 / 32). Shader copies named *_g8.fx / *_g32.fx get the
matching GPURUN_CS_GROUP. Mode "parity": compute and temporal output of each copy vs the 16 base (22 frames, static +
noise, S 0.8 / 2.0). Mode "time": interleaved timing of the compute and temporal paths as _p20_time.py (SDR, sharp and
soft tile, 1080p and 4K). usage: python _p21_group.py parity|time out.json base.fx g8.fx g32.fx"""
import json, random, re, statistics, sys, tempfile
from pathlib import Path
import torch
import acuity_gpu, _p18_temporal as pt
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import run_checked, runner_env
from time_restoration import photograph_tile
from _p18_consistency import RUNNER
from _p20_time import blur

_program = acuity_gpu.program
_WRAP = acuity_gpu.CS_WRAP


def program(w, h, fast=False, compute=True, temporal=False, space=1, shader=acuity_gpu.SHADER, adaptive=1):
    m = re.search(r"_g(\d+)\.fx$", str(shader)); g = m.group(1) if m else "16"
    acuity_gpu.CS_WRAP = _WRAP.replace("numthreads(16, 16, 1)", f"numthreads({g}, {g}, 1)")
    ps, opts = _program(w, h, fast, compute, temporal, space, shader, adaptive)
    if m and "GPURUN_CS_GROUP" in opts: opts = {**opts, "GPURUN_CS_GROUP": m.group(1)}
    return ps, opts


acuity_gpu.program = pt.program = program
acuity_gpu.RUNNER = RUNNER


def parity(out, shaders):
    torch.manual_seed(1)
    img = (torch.rand(3, 256, 384, device="cuda") * 0.6 + 0.2)
    img = torch.nn.functional.interpolate(img[None], scale_factor=2, mode="bilinear")[0][:, :270, :480].contiguous()
    fr = {t: img for t in range(8, 30)}
    for t in range(9, 30): fr[t] = (img + 0.004 * torch.randn_like(img)).clamp(0, 1)
    pt.FIRST = 8; res = {}; base = shaders[0]
    for sh in shaders[1:]:
        for temporal in (False, True):
            for S in (0.8, 2.0):
                a = pt.run((base, True, temporal, 0.65), fr, S); b = pt.run((sh, True, temporal, 0.65), fr, S)
                d = max(float((a[t] - b[t]).abs().max()) for t in a)
                k = f"{sh.stem} {'temporal' if temporal else 'compute'} S{S}"; res[k] = d; print(k, f"max |diff| {d:.3g}", flush=True)
    Path(out).write_text(json.dumps(res, indent=1))


def timing(out, shaders, repeat=9, iters=120):
    paths = {"compute": (True, False), "temporal": (True, True)}
    doc = json.load(open(out)) if Path(out).exists() else {}
    for w, h in ((3840, 2160), (1920, 1080)):
        tile = photograph_tile(w, h)
        for look in ("sharp", "soft"):
            key = f"{w}x{h} {look}"
            if key in doc: continue
            img = tile if look == "sharp" else blur(tile)
            progs = {f"{s.stem} {p}": program(w, h, False, c, t, 1, s, 1) + (t,) for s in shaders for p, (c, t) in paths.items()}
            times = {k: [] for k in progs}
            with tempfile.TemporaryDirectory() as d:
                src = Path(d) / "tile.f32"; image_file(img, src)
                jobs = list(progs); rng = random.Random(21)
                for _ in range(repeat):
                    rng.shuffle(jobs)
                    for k in jobs:
                        ps, opts, t = progs[k]
                        env = runner_env({**opts, "GPURUN_TIMING_INPUT": str(src)})
                        times[k].append(float(run_checked([RUNNER, ps, "--time", w, h, iters, *acuity_gpu.args_for(Controls(), t)], env=env)))
            doc[key] = {k: statistics.median(v) for k, v in times.items()}
            for p in paths:
                print(f"{key} {p:8s}", "  ".join(f"{s.stem} {doc[key][f'{s.stem} {p}']:.4f}" for s in shaders), flush=True)
            Path(out).write_text(json.dumps(doc, indent=1))


if __name__ == "__main__":
    mode, out, *sh = sys.argv[1:]
    (parity if mode == "parity" else timing)(out, [Path(x).resolve() for x in sh])
