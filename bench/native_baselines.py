"""Execute pinned upstream shaders on D3D11, including their native color and pass formats."""
from dataclasses import dataclass, field
from functools import lru_cache
from math import ceil, sqrt
import os
from pathlib import Path
import struct
import subprocess
import tempfile

import numpy as np
import torch
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parent
REF = ROOT / "reference"
EXT = ROOT / "ext"
RUNNER = ROOT / "gpu" / "gpurun.exe"
FXC = ROOT / "build" / "reshadefxc.exe"
LEGACY = REF / "AcuityOriginal.fx"
WORK = ROOT / "research" / "native"
APRON = 8


@dataclass(frozen=True)
class Setting:
    method: str
    values: tuple = ()
    # Each algorithm's customary settings are always included in a search.
    default: bool = field(default=False, compare=False)

    @property
    def name(self):
        return self.method + (" " + "/".join(map(str, self.values)) if self.values else "")


DEFAULTS = (
    Setting("Input", default=True),
    Setting("Original Acuity", (1.0,), True),
    Setting("AMD CAS", (0.0,), True),
    Setting("ReShade CAS", (0.0, 1.0), True),
    Setting("RCAS", (0.2, False), True),
    Setting("NIS", (0.5,), True),
    Setting("LumaSharpen", (0.65, 0.035, 1, 1.0), True),
    Setting("AdaptiveSharpen", (1.0,), True),
)


def sweep():
    """One-dimensional strength sweeps plus controls that change artifact behavior."""
    alternatives = [
        *(Setting("Original Acuity", (s,)) for s in (0.25, 0.5, 0.75, 1.25, 1.5, 2.0, 3.0)),
        *(Setting("AMD CAS", (s,)) for s in (0.25, 0.5, 0.75, 1.0)),
        *(Setting("ReShade CAS", (a, s)) for a in (0.0, 0.5, 1.0) for s in (0.25, 0.5, 0.75, 1.0)),
        *(Setting("RCAS", (s, d)) for d in (False, True) for s in (0.0, 0.1, 0.2, 0.4, 0.7, 1.0, 1.5, 2.0)),
        *(Setting("NIS", (s,)) for s in (0.0, 0.125, 0.25, 0.375, 0.625, 0.75, 0.875, 1.0)),
        *(Setting("LumaSharpen", (s, c, p, 1.0)) for p in (0, 1, 2, 3)
          for c in (0.02, 0.035, 0.07) for s in (0.35, 0.65, 1.25, 2.0, 3.0)),
        *(Setting("AdaptiveSharpen", (s,)) for s in (0.25, 0.45, 0.6, 0.8, 1.25, 1.5, 2.0)),
    ]
    return tuple(dict.fromkeys((*DEFAULTS, *alternatives)))


def run_checked(args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, text=True, capture_output=True, **kwargs).stdout


PERF_MODE = os.environ.get("ACUITY_PERF_MODE") == "1"


@lru_cache(maxsize=None)
def compile_fx(effect, width, height, entries, defines=()):
    WORK.mkdir(parents=True, exist_ok=True)
    # ReShade's current compiler accepts tex2D with an explicit integer offset.
    # The SweetFX CAS source still spells this intrinsic tex2Doffset.
    shader_path = effect
    if effect.name == "CAS.fx":
        shader_path = WORK / "CAS.fx"
        shader_path.write_text(effect.read_text(encoding="utf-8").replace("tex2Doffset(", "tex2D("), encoding="utf-8")
    with tempfile.TemporaryDirectory(dir=WORK) as scratch:
        output = Path(scratch) / "code.hlsl"
        args = [FXC, "--hlsl", "--shader-model", "50", "--width", width, "--height", height,
                "-D", "__RENDERER__=0xb000", "-I", EXT / "reshade-shaders" / "Shaders"]
        if PERF_MODE:  # ReShade Performance Mode: uniforms become specialization constants (default UI values baked)
            args.append("--spec-constants")
        for define in defines:
            args.extend(("-D", define))
        run_checked([*args, "-Fo", output, shader_path])
        source = output.read_text(encoding="utf-8")
    suffix = "_".join(defines).replace("=", "") + ("_perf" if PERF_MODE else "")
    paths = []
    for name, channels in entries:
        # Effects whose pixel shader also reads per-draw constants from its own vertex shader
        # (Acuity's TEXCOORD1/2 settings) get those inputs forwarded; run them with GPURUN_EFFECT_VS.
        signature = source.split(f" F__{name}(", 1)[-1].split(")", 1)[0]
        extra_in = ", nointerpolation float4 settings : TEXCOORD1, nointerpolation float minimum : TEXCOORD2" if "TEXCOORD1" in signature else ""
        call = f"F__{name}(pos, uv{', settings, minimum' if extra_in else ''})"
        result = ["", "", f"float4({call}, 0.0, 1.0)", f"float4({call}, 1.0)", call][channels]
        entry = f"\nfloat4 main(float4 pos : SV_Position, float2 uv : TEXCOORD0{extra_in}) : SV_Target {{ return {result}; }}\n"
        path = WORK / f"{effect.stem}_{name}_{width}x{height}_{suffix}.hlsl"
        path.write_text(source + entry, encoding="utf-8")
        paths.append(path)
    return tuple(paths)


def program(setting, w, h):
    method, args = setting.method, setting.values
    if method == "AMD CAS":
        return REF / "amd_cas.hlsl", (*args, f"i{w}", f"i{h}", 0), {"GPURUN_SRGB": "1"}
    if method == "RCAS":
        stops, denoise = args
        name = "amd_rcas_denoise.hlsl" if denoise else "amd_rcas.hlsl"
        return REF / name, (stops, f"i{w}", f"i{h}", 0), {}
    if method == "NIS":
        return EXT / "nis" / "NIS" / "NIS_Main.hlsl", (0, 0, 0, 0), {"GPURUN_NIS_SHARPNESS": str(args[0])}
    if method == "ReShade CAS":
        effect = EXT / "sweetfx" / "Shaders" / "SweetFX" / "CAS.fx"
        path, = compile_fx(effect, w, h, (("CASPass", 3),))
        return path, (*args, 0, 0), {"GPURUN_SRGB": "1", "GPURUN_LINEAR": "1"}
    if method == "LumaSharpen":
        effect = EXT / "sweetfx" / "Shaders" / "SweetFX" / "LumaSharpen.fx"
        path, = compile_fx(effect, w, h, (("LumaSharpenPass", 3),))
        s, clamp, pattern, bias = args
        return path, (s, clamp, f"i{pattern}", bias, "i0"), {"GPURUN_LINEAR": "1"}
    if method == "AdaptiveSharpen":
        effect = EXT / "rs-legacy" / "Shaders" / "AdaptiveSharpen.fx"
        pre, path = compile_fx(effect, w, h, (("AdaptiveSharpenP0", 2), ("AdaptiveSharpenP1", 3)))
        params = (*args, 0.5, 0.003, 0.167, 0.334, 0.009, 0.25, 0.50, 0.1, 0.056, 0.7)
        return path, params, {"GPURUN_PREPASS": str(pre), "GPURUN_LINEAR": "1"}
    if method == "Original Acuity":
        path, = compile_fx(LEGACY, w, h, (("AcuityPS", 4),), ("ACUITY_TEMPORAL=0",))
        return path, ("i0", *args, 0.9, 0, 0.75, 0.015, 0, "i0"), {}
    if method == "Original Acuity temporal":
        entries = (("AcuitySharpenPS", 4), ("AcuityApplyPS", 4), ("AcuityStorePS", 4))
        pre, path, store = compile_fx(LEGACY, w, h, entries, ("ACUITY_TEMPORAL=1",))
        options = {"GPURUN_PREPASS": str(pre), "GPURUN_LEGACY_STORE": str(store)}
        return path, ("i0", *args, 0.9, 0, 0.75, 0.015, 0, "i0"), options
    if method in ("Acuity HQ", "Acuity Fast", "Acuity Lite", "Acuity HQ fixed", "Acuity Fast fixed", "Acuity Lite fixed"):
        # "fixed" compiles ACUITY_ADAPTIVE=0 (fixed strength); the plain names follow candidate_ref.ADAPTIVE.
        from candidate_gpu import compile_program
        tier = {"HQ": 0, "Fast": 1, "Lite": 2}[method.split()[1]]
        ps, options = compile_program(w, h, tier, 1, adaptive=False if method.endswith("fixed") else None)
        return ps, ("i0", *args, 0, "i0"), options
    if method in ("Codex HQ", "Codex Fast"):
        # The frozen candidate Codex evaluated, kept for paired comparisons with later revisions.
        frozen = REF / "AcuityCandidate.fx"
        defines = (f"ACUITY_FAST={int(method == 'Codex Fast')}", "BUFFER_COLOR_SPACE=1", "ACUITY_TEMPORAL=0")
        path, = compile_fx(frozen, w, h, (("AcuityPS", 4),), defines)
        return path, ("i0", *args, 0, "i0"), {}
    raise ValueError(f"Unknown native method {method}")


def runner_env(options):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GPURUN_")}
    env.update(options)
    return env


def draw(setting, image):
    """Single CHW RGB/RGBA source and unquantized GPU-read RGBA result where possible."""
    if setting.method == "Input":
        return image
    channels, h, w = image.shape
    if channels == 3:
        image = torch.cat((image, torch.ones_like(image[:1])), dim=0)
    src, args, options = program(setting, w, h)
    with tempfile.TemporaryDirectory() as d:
        inp, out = Path(d) / "in.f32", Path(d) / "out.f32"
        image.permute(1, 2, 0).contiguous().cpu().numpy().astype("<f4", copy=False).tofile(inp)
        try:
            run_checked([RUNNER, src, inp, w, h, out, *args], env=runner_env(options))
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"{setting.name}: {exc.stderr}") from exc
        result = np.fromfile(out, dtype="<f4").reshape(h, w, 4)
    if not np.isfinite(result).all():
        raise ValueError(f"Non-finite output from {setting.name}")
    return torch.from_numpy(result).permute(2, 0, 1).to(image.device)


REGIONAL = ("Acuity HQ", "Acuity Fast", "Acuity Lite")


def stack(setting, images, chunk=96):
    """Draw same-size images one at a time in a single runner launch (GPURUN_FRAMES). Effects with regional
    statistics (Acuity's 64 px cells and 3x3 median) must see each image alone, never an atlas."""
    if len(images) > chunk:
        return torch.cat([stack(setting, group, chunk) for group in images.split(chunk)])
    n, c, h, w = images.shape
    if c == 3:
        images = torch.cat((images, torch.ones_like(images[:, :1])), dim=1)
    src, args, options = program(setting, w, h)
    words = [struct.pack("<i", int(a[1:])) if isinstance(a, str) and a.startswith("i") else struct.pack("<f", float(a))
             for a in args]
    words = b"".join(words).ljust(64, bytes(1))
    with tempfile.TemporaryDirectory() as d:
        inp, out, upd = Path(d) / "in.f32", Path(d) / "out.f32", Path(d) / "cb.bin"
        images.permute(0, 2, 3, 1).contiguous().cpu().numpy().astype("<f4", copy=False).tofile(inp)
        upd.write_bytes(words * n)
        env = runner_env({**options, "GPURUN_FRAMES": str(n), "GPURUN_CB_UPDATES": str(upd)})
        try:
            run_checked([RUNNER, src, inp, w, h, out, *args], env=env)
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"{setting.name}: {exc.stderr}") from exc
        result = np.fromfile(out, dtype="<f4").reshape(n, h, w, 4)
    if not np.isfinite(result).all():
        raise ValueError(f"Non-finite output from {setting.name}")
    return torch.from_numpy(result).permute(0, 3, 1, 2)[:, :c].to(images.device)


def batch(setting, images):
    """Pack independent images with clamped aprons. No filter crosses an apron. Regional-statistics effects
    are drawn image by image instead (see stack)."""
    if setting.method == "Input":
        return images
    if setting.method in REGIONAL:
        src, _, options = program(setting, images.shape[-1], images.shape[-2])
        if "GPURUN_STATS" in options:
            return stack(setting, images)
    n, c, h, w = images.shape
    max_cols = 4096 // (w + 2 * APRON)
    max_rows = 4096 // (h + 2 * APRON)
    if n > max_cols * max_rows:
        return torch.cat([batch(setting, group) for group in images.split(max_cols * max_rows)])
    cols = min(max_cols, ceil(sqrt(n * (h + 2 * APRON) / (w + 2 * APRON))))
    rows = ceil(n / cols)
    if rows > max_rows:
        rows = max_rows
        cols = ceil(n / rows)
    tiles = F.pad(images, (APRON,) * 4, mode="replicate")
    th, tw = tiles.shape[-2:]
    if rows * cols > n:
        tiles = torch.cat((tiles, tiles[-1:].expand(rows * cols - n, -1, -1, -1)))
    atlas = tiles.reshape(rows, cols, c, th, tw).permute(2, 0, 3, 1, 4).reshape(c, rows * th, cols * tw)
    out = draw(setting, atlas)[:c]
    out = out.reshape(c, rows, th, cols, tw).permute(1, 3, 0, 2, 4).reshape(rows * cols, c, th, tw)
    return out[:n, :, APRON:APRON + h, APRON:APRON + w].contiguous()


def time(setting, w, h, iterations=180, image_file=None):
    """Timestamp one complete filter, including its passes, on the current adapter."""
    src, args, options = program(setting, w, h)
    if image_file:
        options = {**options, "GPURUN_TIMING_INPUT": str(image_file)}
    return float(run_checked([RUNNER, src, "--time", w, h, iterations, *args], env=runner_env(options)))
