"""P18 criterion 8 (research/P18_RESEARCH.md): interleaved D3D11 timing of HQ default (ACUITY_ADAPTIVE=1) on the pixel,
compute (ACUITY_COMPUTE=1) and temporal (ACUITY_TEMPORAL=1) paths for P16, P17 and P18, at 4K, 1440p and 1080p.
All through gpu/gpurun_p18.exe (runs the edge-directed pre-pass before the compute pass). Median of `repeat`.
ACUITY_PERF_MODE=1 compiles with --spec-constants (ReShade Performance Mode).
usage: python _time_p18.py out.json [p18.fx [extra.fx ...]]"""
import json, random, statistics, sys, tempfile
from pathlib import Path
from acuity_gpu import args_for, program
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import run_checked, runner_env
from time_restoration import photograph_tile
from _p18_consistency import RUNNER, P16, P17

ROOT = Path(__file__).resolve().parent


def main(out, p18, *extra, repeat=11, iters=120):
    shaders = {"P16": P16, "P17": P17, "P18": p18, **{Path(x).stem: Path(x).resolve() for x in extra}}
    paths = {"pixel": (False, False), "compute": (True, False), "temporal": (True, True)}
    doc = {}
    for w, h in ((3840, 2160), (2560, 1440), (1920, 1080)):
        progs = {f"{s} {p}": program(w, h, False, c, t, 1, sh, 1) + (t,) for s, sh in shaders.items() for p, (c, t) in paths.items()}
        times = {k: [] for k in progs}
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "tile.f32"; image_file(photograph_tile(w, h), src)
            jobs = list(progs); rng = random.Random(18)
            for _ in range(repeat):
                rng.shuffle(jobs)
                for k in jobs:
                    ps, opts, t = progs[k]
                    env = runner_env({**opts, "GPURUN_TIMING_INPUT": str(src)})
                    times[k].append(float(run_checked([RUNNER, ps, "--time", w, h, iters, *args_for(Controls(), t)], env=env)))
        doc[f"{w}x{h}"] = {k: {"median": statistics.median(v), "min": min(v), "max": max(v)} for k, v in times.items()}
        for p in paths:
            print(f"{w}x{h} {p:8s}", "  ".join(f"{s} {doc[f'{w}x{h}'][f'{s} {p}']['median']:.4f}" for s in shaders), flush=True)
    Path(out).write_text(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "experimental" / "AcuityP18.fx").resolve(), *sys.argv[3:])
