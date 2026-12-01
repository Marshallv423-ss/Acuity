"""Isolate the cost of the regional passes: variants of Acuity.fx, interleaved 4K/1080p timing.
Usage: python _tprobe.py scratchdir WxH fast [variant ...]"""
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


Q16 = (("#define _ACUITY_BLOCKS_X ((BUFFER_WIDTH + 7) / 8)", "#define _ACUITY_BLOCKS_X ((BUFFER_WIDTH + 15) / 16)"),
       ("#define _ACUITY_BLOCKS_Y ((BUFFER_HEIGHT + 7) / 8)", "#define _ACUITY_BLOCKS_Y ((BUFFER_HEIGHT + 15) / 16)"),
       ("#define _ACUITY_CELLS_X ((_ACUITY_BLOCKS_X + 7) / 8)", "#define _ACUITY_CELLS_X ((_ACUITY_BLOCKS_X + 3) / 4)"),
       ("#define _ACUITY_CELLS_Y ((_ACUITY_BLOCKS_Y + 7) / 8)", "#define _ACUITY_CELLS_Y ((_ACUITY_BLOCKS_Y + 3) / 4)"),
       ("    int2 origin = int2(position.xy) * 8;\n    float2 sum = float2(0.0, 0.0);\n    int column",
        "    int2 origin = int2(position.xy) * 16 + 4;\n    float2 sum = float2(0.0, 0.0);\n    int column"),
       ("    int2 origin = int2(position.xy) * 8;\n    float2 sum = float2(0.0, 0.0);\n    [unroll] for (int y = 0; y < 8; y++)\n    {\n        [unroll] for (int x = 0; x < 8; x++)",
        "    int2 origin = int2(position.xy) * 4;\n    float2 sum = float2(0.0, 0.0);\n    [unroll] for (int y = 0; y < 4; y++)\n    {\n        [unroll] for (int x = 0; x < 4; x++)"))
LOOKUP = ("    settings.x *= AcuityScale(pix);\n#if _ACUITY_LITE", "#if _ACUITY_LITE")
FLAT = (("        [branch] if (pix.x <= _ACUITY_LAST_PIXEL.x && pix.y <= _ACUITY_LAST_PIXEL.y)\n        {\n            float c = AcuityCue(_ACUITY_FETCH(0, 0));\n            sum += AcuityOverlap",
          "        {\n            float inside = (pix.x <= _ACUITY_LAST_PIXEL.x && pix.y <= _ACUITY_LAST_PIXEL.y) ? 1.0 : 0.0;\n            float c = AcuityCue(_ACUITY_FETCH(0, 0));\n            sum += inside * AcuityOverlap"),
        ("            sum += inside * AcuityOverlap(AcuityCue(_ACUITY_FETCH(-1, 0)), c, AcuityCue(_ACUITY_FETCH(1, 0))) +\n                   AcuityOverlap(",
         "            sum += inside * (AcuityOverlap(AcuityCue(_ACUITY_FETCH(-1, 0)), c, AcuityCue(_ACUITY_FETCH(1, 0))) +\n                   AcuityOverlap("),
        ("AcuityCue(_ACUITY_FETCH(0, 1)));\n        }\n    }\n    return sum;", "AcuityCue(_ACUITY_FETCH(0, 1))));\n        }\n    }\n    return sum;"))
EMPTY = (("    return sum;\n}\n\nfloat AcuityCellPS", "    return float2(1.0, 2.0) + 0.0 * sum.x;\n}\n\nfloat AcuityCellPS"),
         ("    [unroll] for (int y = 0; y < 8; y++)\n    {\n        [unroll] for (int x = 0; x < 8; x++)",
          "    [unroll] for (int y = 0; y < 1; y++)\n    {\n        [unroll] for (int x = 0; x < 1; x++)"))
VD = Path(__file__).resolve().parent / "_variants"
GOB = ((VD / "blockorig.hlsl").read_text(encoding="utf-8").rstrip("\n"), (VD / "blockgob.hlsl").read_text(encoding="utf-8").rstrip("\n"))
GOB16 = (GOB,
         ("#define _ACUITY_BLOCKS_X ((BUFFER_WIDTH + 7) / 8)", "#define _ACUITY_BLOCKS_X ((BUFFER_WIDTH + 15) / 16)"),
         ("#define _ACUITY_BLOCKS_Y ((BUFFER_HEIGHT + 7) / 8)", "#define _ACUITY_BLOCKS_Y ((BUFFER_HEIGHT + 15) / 16)"),
         ("#define _ACUITY_CELLS_X ((_ACUITY_BLOCKS_X + 7) / 8)", "#define _ACUITY_CELLS_X ((_ACUITY_BLOCKS_X + 3) / 4)"),
         ("#define _ACUITY_CELLS_Y ((_ACUITY_BLOCKS_Y + 7) / 8)", "#define _ACUITY_CELLS_Y ((_ACUITY_BLOCKS_Y + 3) / 4)"),
         Q16[-1])
HWB = (("sampler AcuityCells { Texture = AcuityCellTex; MinFilter = POINT; MagFilter = POINT; MipFilter = POINT; AddressU = CLAMP; AddressV = CLAMP; };",
        "sampler AcuityCells { Texture = AcuityCellTex; MinFilter = POINT; MagFilter = POINT; MipFilter = POINT; AddressU = CLAMP; AddressV = CLAMP; };\nsampler AcuityCellsLinear { Texture = AcuityCellTex; MinFilter = LINEAR; MagFilter = LINEAR; MipFilter = POINT; AddressU = CLAMP; AddressV = CLAMP; };"),
       ((VD / "scaleorig.hlsl").read_text(encoding="utf-8").rstrip("\n"), (VD / "scalehw.hlsl").read_text(encoding="utf-8").rstrip("\n")))
B4 = (((VD / "blockorig.hlsl").read_text(encoding="utf-8").rstrip(chr(10)), (VD / "block4.hlsl").read_text(encoding="utf-8").rstrip(chr(10))),)
V = {
    "gather-exact": lambda: (Path(__import__("os").environ["TEMP"]) / "diag" / "Acuity.fx", 1),
    "block4": lambda: (variant("block4", *B4), 1),
    "block4-hwb": lambda: (variant("block4hwb", *B4, *HWB), 1),
    "gob16": lambda: (variant("gob16", *GOB16), 1),
    "hwbilinear": lambda: (variant("hwb", *HWB), 1),
    "gob16-hwb": lambda: (variant("gob16hwb", *GOB16, *HWB), 1),
    "empty": lambda: (variant("empty", *EMPTY), 1),
    "empty-nolookup": lambda: (variant("emptynl", *EMPTY, LOOKUP), 1),
    "flat": lambda: (variant("flat", *FLAT), 1),
    "flat-quad16": lambda: (variant("flatq", *FLAT, *Q16), 1),
    "full": lambda: (variant("full"), 1),
    "fixed": lambda: (variant("fixed"), 0),
    "quad16": lambda: (variant("quad16", *Q16), 1),
    "quad16-nolookup": lambda: (variant("quad16nl", *Q16, LOOKUP), 1),
    "no-lookup": lambda: (variant("nolookup", LOOKUP), 1),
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
