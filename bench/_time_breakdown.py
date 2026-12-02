"""Where the adaptive cost goes (W8): per tier, D3D11 timing of
  fixed   = ACUITY_ADAPTIVE=0 main pass only
  stats   = the three regional statistics passes + the fixed main pass (A1 stats wrap, A0 pixel shader)
  default = ACUITY_ADAPTIVE=1 (stats + main pass with regional read, gate and band term)
so stats - fixed = statistics passes, default - stats = regional read + band term in the main pass.
Interleaved, median of `repeat`. usage: python _time_breakdown.py out.json [fx]"""
import json, random, statistics, sys, tempfile
from pathlib import Path
from acuity_gpu import SHADER, args_for, program
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import RUNNER, run_checked, runner_env
from time_restoration import photograph_tile


def main(out, shader=SHADER, repeat=9, iters=120):
    doc = {}
    for w, h in ((3840, 2160), (2560, 1440), (1920, 1080)):
        progs = {}
        for tier, f in (("HQ", 0), ("Fast", 1), ("Lite", 2)):
            ps0, o0 = program(w, h, f, False, False, 1, shader, 0)
            ps1, o1 = program(w, h, f, False, False, 1, shader, 1)
            progs[f"{tier} fixed"] = (ps0, o0); progs[f"{tier} default"] = (ps1, o1)
            progs[f"{tier} stats+fixed"] = (ps0, {**o1, "GPURUN_EFFECT_VS": o0.get("GPURUN_EFFECT_VS", "F__AcuityVS")})
        times = {k: [] for k in progs}
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "tile.f32"; image_file(photograph_tile(w, h), src)
            jobs = list(progs); rng = random.Random(5)
            for _ in range(repeat):
                rng.shuffle(jobs)
                for k in jobs:
                    ps, opts = progs[k]
                    env = runner_env({**opts, "GPURUN_TIMING_INPUT": str(src)})
                    times[k].append(float(run_checked([RUNNER, ps, "--time", w, h, iters, *args_for(Controls(), False)], env=env)))
        doc[f"{w}x{h}"] = r = {k: statistics.median(v) for k, v in times.items()}
        for tier in ("HQ", "Fast", "Lite"):
            a, b, c = r[f"{tier} fixed"], r[f"{tier} stats+fixed"], r[f"{tier} default"]
            print(f"{w}x{h} {tier:4s} fixed {a:.4f}  stats passes +{b - a:.4f}  regional+band in main +{c - b:.4f}  default {c:.4f} ms", flush=True)
    Path(out).write_text(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else SHADER)
