"""Interleaved D3D11 timing of Acuity shader variants (optimization candidates) against the production shader.
Per variant and tier: fixed (ACUITY_ADAPTIVE=0) and default (=1), at 4K, 1440p and 1080p; median of `repeat`.
ACUITY_PERF_MODE=1 compiles with --spec-constants (ReShade Performance Mode).
usage: python _time_variants.py out.json name=path.fx [name=path.fx ...]"""
import json, random, statistics, sys, tempfile
from pathlib import Path
from acuity_gpu import SHADER, args_for, program
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import RUNNER, run_checked, runner_env
from time_restoration import photograph_tile


def main(out, variants, repeat=11, iters=120):
    doc = {}
    for w, h in ((3840, 2160), (2560, 1440), (1920, 1080)):
        progs = {}
        for vn, path in variants.items():
            for tier, f in (("HQ", 0), ("Fast", 1), ("Lite", 2)):
                for mode, a in (("fixed", 0), ("default", 1)):
                    progs[f"{vn} {tier} {mode}"] = program(w, h, f, False, False, 1, path, a)
        times = {k: [] for k in progs}
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "tile.f32"; image_file(photograph_tile(w, h), src)
            jobs = list(progs); rng = random.Random(3)
            for _ in range(repeat):
                rng.shuffle(jobs)
                for k in jobs:
                    ps, opts = progs[k]
                    env = runner_env({**opts, "GPURUN_TIMING_INPUT": str(src)})
                    times[k].append(float(run_checked([RUNNER, ps, "--time", w, h, iters, *args_for(Controls(), False)], env=env)))
        doc[f"{w}x{h}"] = {k: {"median": statistics.median(v), "min": min(v), "max": max(v)} for k, v in times.items()}
        base = list(variants)[0]
        for tier in ("HQ", "Fast", "Lite"):
            for mode in ("fixed", "default"):
                b = doc[f"{w}x{h}"][f"{base} {tier} {mode}"]["median"]
                row = "  ".join(f"{vn} {doc[f'{w}x{h}'][f'{vn} {tier} {mode}']['median']:.4f} ({100 * (doc[f'{w}x{h}'][f'{vn} {tier} {mode}']['median'] / b - 1):+.1f}%)" for vn in variants)
                print(f"{w}x{h} {tier:4s} {mode:7s} {row}", flush=True)
    Path(out).write_text(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], {a.split("=", 1)[0]: Path(a.split("=", 1)[1]).resolve() for a in sys.argv[2:]})
