"""P17c HQ default cost split at 4K and 1080p (RTX 5070, D3D11, interleaved, median of 11): P16, P17a (SPg only),
P17c with the pre-passes but without the main-pass tangent taps (passes the shader file whose tangent call was
removed), and full P17c. usage: python _time_p17c_split.py out.json P16=.. P17a=.. prepass=.. P17c=.."""
import json, random, statistics, sys, tempfile
from pathlib import Path
from acuity_gpu import args_for, program
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import RUNNER, run_checked, runner_env
from time_restoration import photograph_tile

variants = {a.split("=", 1)[0]: Path(a.split("=", 1)[1]).resolve() for a in sys.argv[2:]}
doc = {}
for w, h in ((3840, 2160), (1920, 1080)):
    progs = {vn: program(w, h, 0, False, False, 1, p, 1) for vn, p in variants.items()}
    times = {k: [] for k in progs}
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "tile.f32"; image_file(photograph_tile(w, h), src)
        jobs = list(progs); rng = random.Random(5)
        for _ in range(11):
            rng.shuffle(jobs)
            for k in jobs:
                ps, opts = progs[k]
                times[k].append(float(run_checked([RUNNER, ps, "--time", w, h, 120, *args_for(Controls(), False)],
                                                  env=runner_env({**opts, "GPURUN_TIMING_INPUT": str(src)}))))
    doc[f"{w}x{h}"] = {k: statistics.median(v) for k, v in times.items()}
    print(f"{w}x{h} HQ default " + "  ".join(f"{k} {v:.4f}" for k, v in doc[f"{w}x{h}"].items()), flush=True)
Path(sys.argv[1]).write_text(json.dumps(doc, indent=1))
