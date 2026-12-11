"""P20: interleaved D3D11 timing (gpu/gpurun_p18.exe, HQ default, ACUITY_ADAPTIVE=1) of P19, the P20 candidate and
variants on the pixel, compute and temporal paths, colour spaces 1 (SDR), 2 (scRGB) and 3 (HDR10), on the photograph
tile ("sharp") and the same tile blurred (Gaussian sigma 1.4, "soft": the chroma term runs). Median of `repeat`.
ACUITY_PERF_MODE=1 compiles with --spec-constants (ReShade Performance Mode).
usage: python _p20_time.py out.json name=path.fx [name=path.fx ...]"""
import json, random, statistics, sys, tempfile
from pathlib import Path
import torch
from acuity_gpu import args_for, program
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import run_checked, runner_env
from time_restoration import photograph_tile
from _p18_consistency import RUNNER
import _p20_hdr as H

def blur(x):
    k = torch.exp(-torch.arange(-4, 5, dtype=torch.float32) ** 2 / (2 * 1.4 ** 2)); k = (k / k.sum()).to(x.device)
    y = torch.nn.functional.pad(x.reshape(-1, 1, *x.shape[-2:]), (4, 4, 4, 4), mode="replicate")
    y = torch.nn.functional.conv2d(torch.nn.functional.conv2d(y, k.view(1, 1, 1, 9)), k.view(1, 1, 9, 1))
    return y.reshape(x.shape)

def main(out, shaders, repeat=9, iters=120):
    paths = {"pixel": (False, False), "compute": (True, False), "temporal": (True, True)}
    doc = json.load(open(out)) if Path(out).exists() else {}
    for w, h in ((3840, 2160), (1920, 1080)):
        tile = photograph_tile(w, h)
        for look in ("sharp", "soft"):
            img = tile if look == "sharp" else blur(tile)
            for space in (1, 2, 3):
                key = f"{w}x{h} {look} space{space}"
                if key in doc: continue
                progs = {f"{s} {p}": program(w, h, False, c, t, space, sh, 1) + (t,) for s, sh in shaders.items() for p, (c, t) in paths.items()}
                times = {k: [] for k in progs}
                with tempfile.TemporaryDirectory() as d:
                    src = Path(d) / "tile.f32"
                    x = img if space == 1 else H.to_space(img.cuda(), space).cpu()
                    image_file(x, src)
                    jobs = list(progs); rng = random.Random(20)
                    for _ in range(repeat):
                        rng.shuffle(jobs)
                        for k in jobs:
                            ps, opts, t = progs[k]
                            env = runner_env({**opts, "GPURUN_TIMING_INPUT": str(src)})
                            times[k].append(float(run_checked([RUNNER, ps, "--time", w, h, iters, *args_for(Controls(), t)], env=env)))
                doc[key] = {k: {"median": statistics.median(v), "min": min(v), "max": max(v)} for k, v in times.items()}
                for p in paths:
                    print(f"{key} {p:8s}", "  ".join(f"{s} {doc[key][f'{s} {p}']['median']:.4f}" for s in shaders), flush=True)
                Path(out).write_text(json.dumps(doc, indent=1))

if __name__ == "__main__":
    main(sys.argv[1], {a.split("=", 1)[0]: Path(a.split("=", 1)[1]).resolve() for a in sys.argv[2:]})
