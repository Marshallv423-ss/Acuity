"""Isolate the cost of the regional passes: variants of Acuity.fx, interleaved 4K/1080p timing.
Usage: python _tprobe2.py scratchdir WxH fast [variant ...]"""
import random, statistics, tempfile, sys
from pathlib import Path
from acuity_gpu import program, args_for
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import RUNNER, run_checked, runner_env
from time_restoration import photograph_tile

SRC = Path("../Acuity.fx").read_text(encoding="utf-8")
SCR = Path(sys.argv[1]); SCR.mkdir(exist_ok=True)


def variant(name, *reps):
    s = SRC
    for a, b in reps:
        assert a in s, a
        s = s.replace(a, b)
    p = SCR / f"{name}.fx"
    p.write_text(s, encoding="utf-8")
    return p


NOLOOK = ("    settings = AcuityRegional(settings, pix);", "")
CONSTLOOK = ("    float2 region = tex2Dlod(AcuityScaleLinear, float4(texel / float2(_ACUITY_CELLS_X, _ACUITY_CELLS_Y), 0.0, 0.0)).xy;",
             "    float2 region = float2(1.0, 0.004) + 0.0 * texel;")
V = {
    "full": lambda: (variant("full"), 1),
    "fixed": lambda: (variant("fixed"), 0),
    "no-lookup": lambda: (variant("nolookup", NOLOOK), 1),
    "const-lookup": lambda: (variant("constlookup", CONSTLOOK), 1),
}
w, h = (int(v) for v in sys.argv[2].split("x"))
fast = int(sys.argv[3])
names = sys.argv[4:] or list(V)
progs = {}
for k in names:
    path, ad = V[k]()
    progs[k] = program(w, h, fast, False, False, 1, path, ad)
res = {k: [] for k in progs}
with tempfile.TemporaryDirectory() as d:
    src = Path(d) / "t.f32"
    image_file(photograph_tile(w, h), src)
    order = list(progs)
    rng = random.Random(1)
    for _ in range(int(__import__("os").environ.get("REPEAT", "5"))):
        rng.shuffle(order)
        for k in order:
            ps, opts = progs[k]
            res[k].append(float(run_checked([RUNNER, ps, "--time", w, h, 120, *args_for(Controls(), False)],
                                            env=runner_env({**opts, "GPURUN_TIMING_INPUT": str(src)}))))
for k, v in res.items():
    print(f"{w}x{h} fast={fast} {k:16s} {statistics.median(v):.4f} ms")
