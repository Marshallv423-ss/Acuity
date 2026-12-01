"""Interleaved 4K timing of Acuity.fx variants (spatial AcuityPS), using Codex's photo-tile timing input.
Usage: python perf_probe.py variantA.fx variantB.fx ... [--fast] [--res 3840x2160] [--repeat 5]"""
import argparse, statistics, random, tempfile
from pathlib import Path
from native_baselines import compile_fx, run_checked, runner_env, RUNNER
from candidate_gpu import image_file, bindings
from candidate_ref import Controls
from time_restoration import photograph_tile


def time_variants(paths, fast=False, w=3840, h=2160, repeat=5, iters=120, controls=Controls(), extra_defines=()):
    progs = {}
    for p in paths:
        ps, = compile_fx(Path(p), w, h, (("AcuityPS", 4),), (f"ACUITY_FAST={int(fast)}", "BUFFER_COLOR_SPACE=1", "ACUITY_TEMPORAL=0", *extra_defines))
        progs[str(p)] = ps
    res = {k: [] for k in progs}
    rng = random.Random(3)
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "tile.f32"
        image_file(photograph_tile(w, h), src)
        args = bindings(controls)[:-1]
        order = list(progs)
        for _ in range(repeat):
            rng.shuffle(order)
            for k in order:
                res[k].append(float(run_checked([RUNNER, progs[k], "--time", w, h, iters, *args],
                                                env=runner_env({"GPURUN_TIMING_INPUT": str(src)}))))
    return {k: statistics.median(v) for k, v in res.items()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--res", default="3840x2160")
    ap.add_argument("--repeat", type=int, default=5)
    a = ap.parse_args()
    w, h = map(int, a.res.split("x"))
    for k, v in time_variants(a.paths, a.fast, w, h, a.repeat).items():
        print(f"{v:.4f} ms  {Path(k).name}")
