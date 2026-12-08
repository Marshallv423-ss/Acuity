"""Run and time Acuity.fx (pixel-shader path or shared-memory compute path) through ReShade-generated HLSL on D3D11."""
import random, statistics, subprocess, tempfile
from pathlib import Path

import numpy as np
import torch

from candidate_gpu import bindings, image_file
from candidate_ref import Controls
from native_baselines import RUNNER, compile_fx, run_checked, runner_env

ROOT = Path(__file__).resolve().parent
SHADER = ROOT.parent / "Acuity.fx"
CS_WRAP = """
[numthreads(16, 16, 1)]
void main(uint3 id : SV_DispatchThreadID, uint3 group : SV_GroupID, uint3 thread : SV_GroupThreadID, uint index : SV_GroupIndex)
{
    F__AcuityCS(id, group, thread, index);
}
"""


def program(w, h, fast=False, compute=True, temporal=False, space=1, shader=SHADER, adaptive=1):
    defines = (f"ACUITY_FAST={int(fast)}", f"BUFFER_COLOR_SPACE={space}", f"ACUITY_TEMPORAL={int(temporal)}",
               f"ACUITY_COMPUTE={int(compute)}", f"ACUITY_ADAPTIVE={int(adaptive)}")
    cs_path = compute or temporal
    ps, = compile_fx(Path(shader), w, h, ((("AcuityApplyPS" if cs_path else "AcuityPS"), 4),), defines)
    vs = {"GPURUN_EFFECT_VS": "F__AcuityVS"}  # every Acuity revision defines AcuityVS; use it as ReShade does
    source = ps.read_text(encoding="utf-8").split(chr(10) + "float4 main(float4", 1)[0]
    if "F__AcuityCellPS" in source:  # regional statistics passes (ACUITY_ADAPTIVE=1 revisions)
        stats = ps.with_name(ps.stem + "_stats.hlsl")
        regional = "F__AcuityScalePS" in source  # ACUITY_ADAPTIVE=2 (three passes)
        stats.write_text(source + (STATS_WRAP if regional else STATS_WRAP_NOISE), encoding="utf-8")
        vs["GPURUN_STATS"] = str(stats)
        vs["GPURUN_STATS_PASSES"] = "3" if regional else "2"
    if not cs_path:
        return ps, {**vs, **fullres_options(ps, source)}
    cs = ps.with_name(ps.stem + "_cs.hlsl")
    cs.write_text(source + CS_WRAP, encoding="utf-8")
    return ps, {**vs, "GPURUN_ACUITY_CS": str(cs), "GPURUN_CS_GROUP": "16", **cs_fullres_options(ps, source)}


def cs_fullres_options(ps, source):
    """P18: the edge-directed pre-pass also runs on the compute path. Binds its output for the compute pass, moves the
    history to the slot ReShade assigned and binds the filtered backbuffer (chroma term) for the apply pass.
    Needs gpu/gpurun built from the P18 source (GPURUN_HISTORY_SLOT, GPURUN_LINEAR_INPUT_SLOT). {} for earlier shaders."""
    full = fullres_options(ps, source)
    if not full:
        return {}
    import re
    history = re.search(r"__V__AcuityHistoryRead0_t : register\(t(\d+)\)", source)
    linear = re.search(r"__V__AcuityBackBufferLinear_t : register\(t(\d+)\)", source)
    if not history:
        raise RuntimeError("Unexpected compute-path resource layout")
    full["GPURUN_HISTORY_SLOT"] = history.group(1)
    if linear:
        full["GPURUN_LINEAR_INPUT_SLOT"] = linear.group(1)
    return full


FULLRES_WRAP = """
float4 full0_main(float4 pos : SV_Position, float2 uv : TEXCOORD0) : SV_Target { return F__AcuityGradientPS(pos, uv); }
float4 full1_main(float4 pos : SV_Position, float2 uv : TEXCOORD0) : SV_Target { return F__AcuityTensorPS(pos, uv); }
"""

FULLRES_CS_WRAP = """
[numthreads(16, 16, 1)]
void full0_main(uint3 id : SV_DispatchThreadID, uint3 group : SV_GroupID, uint index : SV_GroupIndex) { F__AcuityGradientCS(id, group, index); }
"""


def fullres_options(ps, source):
    """P17c research shader (bench/experimental/AcuityP17c.fx): Gradient and Tensor full-resolution pre-passes.
    Returns the gpurun options binding their outputs to the t-slots ReShade assigned; {} for other shaders."""
    if "F__AcuityGradientPS" not in source:
        return {}
    import re
    slot = {name: re.search(rf"__V__{name}_t : register\(t(\d+)\)", source) for name in ("AcuityGradient", "AcuityTensor", "AcuityTensorLinear", "AcuityGradientLinear")}
    if not slot["AcuityGradient"]:
        raise RuntimeError("Unexpected full-resolution pass resource layout")
    if "F__AcuityGradientCS" in source:  # P17h ACUITY_TANGENT_CS: the packed pre-pass as a compute shader (u0, t0)
        full = ps.with_name(ps.stem + "_full.hlsl")
        full.write_text(source + FULLRES_CS_WRAP, encoding="utf-8")
        return {"GPURUN_FULLRES": str(full), "GPURUN_FULLRES_CS": "1",
                "GPURUN_FULLRES_SLOTS": slot["AcuityGradient"].group(1) + "," + slot["AcuityGradientLinear"].group(1)}
    if "F__AcuityTensorPS" not in source:  # D10 (ACUITY_TANGENT_LOCAL): gradient pass only
        full = ps.with_name(ps.stem + "_full.hlsl")
        full.write_text(source + FULLRES_WRAP.split("float4 full1_main")[0], encoding="utf-8")
        return {"GPURUN_FULLRES": str(full), "GPURUN_FULLRES_SLOTS": slot["AcuityGradient"].group(1) + "," + slot["AcuityGradientLinear"].group(1)}
    if not slot["AcuityTensor"]:
        raise RuntimeError("Unexpected full-resolution pass resource layout")
    gradient = slot["AcuityGradient"].group(1) + ("," + slot["AcuityGradientLinear"].group(1) if slot["AcuityGradientLinear"] else "")  # D8 (ACUITY_TANGENT_DETAIL)
    slot = {k: v.group(1) if v else slot["AcuityTensor"].group(1) for k, v in slot.items()}
    full = ps.with_name(ps.stem + "_full.hlsl")
    full.write_text(source + FULLRES_WRAP, encoding="utf-8")
    return {"GPURUN_FULLRES": str(full),
            "GPURUN_FULLRES_SLOTS": f"{gradient}:{slot['AcuityTensor']},{slot['AcuityTensorLinear']}"}


STATS_WRAP = """
float4 block_main(float4 pos : SV_Position, float2 uv : TEXCOORD0) : SV_Target { return F__AcuityBlockPS(pos, uv); }
float4 cell_main(float4 pos : SV_Position, float2 uv : TEXCOORD0) : SV_Target { return float4(F__AcuityCellPS(pos, uv), 0, 0); }
float4 scale_main(float4 pos : SV_Position, float2 uv : TEXCOORD0) : SV_Target { return float4(F__AcuityScalePS(pos, uv), 0, 0); }
"""
STATS_WRAP_NOISE = """
float4 block_main(float4 pos : SV_Position, float2 uv : TEXCOORD0) : SV_Target { return float4(F__AcuityBlockPS(pos, uv), 0, 0, 0); }
float4 cell_main(float4 pos : SV_Position, float2 uv : TEXCOORD0) : SV_Target { return float4(F__AcuityCellPS(pos, uv), 0, 0, 0); }
"""


def args_for(controls, temporal, frame=0, ms=16.667):
    b = bindings(controls)
    return (*b, f"i{frame}", ms) if temporal else b[:-1]


def draw(image, controls=Controls(), fast=False, compute=True, space=1, shader=SHADER):
    """Single spatial frame; image (C,H,W) float. Returns float RGBA (4,H,W)."""
    c, h, w = image.shape
    if c == 3:
        image = torch.cat((image, torch.ones_like(image[:1])), 0)
    ps, opts = program(w, h, fast, compute, False, space, shader)
    opts["GPURUN_FLOAT_INPUT"] = "1"
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "in.f32", Path(d) / "out.f32"
        image_file(image.unsqueeze(0), src)
        run_checked([RUNNER, ps, src, w, h, out, *args_for(controls, False)], env=runner_env(opts))
        res = np.fromfile(out, dtype="<f4").reshape(h, w, 4)
    return torch.from_numpy(res).permute(2, 0, 1).to(image.device)


def time_configs(configs, w=3840, h=2160, repeat=5, iters=120, tile=None):
    """configs: dict label -> (shader, fast, compute, temporal, controls). Interleaved medians in ms."""
    from time_restoration import photograph_tile
    progs = {k: program(w, h, f, cp, tm, 1, sh) + (tm, ct) for k, (sh, f, cp, tm, ct) in configs.items()}
    res = {k: [] for k in configs}
    rng = random.Random(5)
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "tile.f32"
        image_file(photograph_tile(w, h) if tile is None else tile, src)
        order = list(configs)
        for _ in range(repeat):
            rng.shuffle(order)
            for k in order:
                ps, opts, tm, ct = progs[k]
                env = runner_env({**opts, "GPURUN_TIMING_INPUT": str(src)})
                res[k].append(float(run_checked([RUNNER, ps, "--time", w, h, iters, *args_for(ct, tm)], env=env)))
    return {k: statistics.median(v) for k, v in res.items()}


if __name__ == "__main__":
    ref = ROOT / "reference"
    cfg = {
        "New HQ compute": (SHADER, False, True, False, Controls()),
        "New HQ pixel": (SHADER, False, False, False, Controls()),
        "New Fast compute": (SHADER, True, True, False, Controls()),
        "New Fast pixel": (SHADER, True, False, False, Controls()),
        "New HQ temporal": (SHADER, False, True, True, Controls()),
    }
    for res in ((3840, 2160), (1920, 1080)):
        for k, v in time_configs(cfg, *res).items():
            print(f"{res[0]}x{res[1]} {k:20s} {v:.4f} ms", flush=True)
