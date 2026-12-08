"""Validate and time the candidate through ReShade-generated HLSL on D3D11."""
import argparse
from dataclasses import fields, replace
from pathlib import Path
import struct
import subprocess
import tempfile

import numpy as np
import torch

from benchmark_spatial import write_json
from candidate_ref import Controls, encode_hdr, sequence as ref_sequence, spatial
from common import DEV, gauss_blur, q8
from native_baselines import FXC, REF, RUNNER, compile_fx, run_checked, runner_env

CANDIDATE = REF.parent.parent / "Acuity.fx"


def bindings(controls):
    return tuple(f"i{v}" if k.name in ("preset", "debug") else v
                 for k, v in zip(fields(Controls), vars(controls).values(), strict=True))


def compile_program(w, h, fast, space, temporal=False, adaptive=None):
    """adaptive=None follows candidate_ref.ADAPTIVE (the shader default is ACUITY_ADAPTIVE=1)."""
    import candidate_ref
    adaptive = candidate_ref.ADAPTIVE if adaptive is None else adaptive
    defines = (f"ACUITY_FAST={int(fast)}", f"BUFFER_COLOR_SPACE={space}", f"ACUITY_TEMPORAL={int(temporal)}",
               f"ACUITY_ADAPTIVE={int(adaptive)}")
    entry = "AcuityApplyPS" if temporal else "AcuityPS"
    ps, = compile_fx(CANDIDATE, w, h, ((entry, 4),), defines)
    source = ps.read_text(encoding="utf-8").split("\nfloat4 main(float4", 1)[0]
    options = {"GPURUN_EFFECT_VS": "F__AcuityVS"}
    if adaptive:
        from acuity_gpu import STATS_WRAP, STATS_WRAP_NOISE
        regional = True  # P11: every adaptive tier runs the three statistics passes (softness gate and band term)
        if f"register(t{3 if regional else 2})" not in source or ("F__AcuityScalePS" in source) != regional:
            raise RuntimeError("Unexpected regional-statistics resource layout")
        stats = ps.with_name(ps.stem + "_stats.hlsl")
        stats.write_text(source + (STATS_WRAP if regional else STATS_WRAP_NOISE), encoding="utf-8")
        options["GPURUN_STATS"] = str(stats)
        options["GPURUN_STATS_PASSES"] = "3" if regional else "2"
    if not temporal:
        from acuity_gpu import fullres_options
        return ps, {**options, **fullres_options(ps, source)}
    compute = ps.with_name(ps.stem + "_compute.hlsl")
    if "uint V__AcuityFrame;" not in source or "register(u2)" not in source:
        raise RuntimeError("Unexpected temporal shader resource or uniform layout")
    compute.write_text(source + """
[numthreads(16, 16, 1)]
void main(uint3 id : SV_DispatchThreadID, uint3 group : SV_GroupID, uint3 thread : SV_GroupThreadID, uint index : SV_GroupIndex)
{
    F__AcuityCS(id, group, thread, index);
}
""", encoding="utf-8")
    options.update({"GPURUN_ACUITY_CS": str(compute), "GPURUN_CS_GROUP": "16"})
    from acuity_gpu import cs_fullres_options  # P18: edge-directed pre-pass on the compute path
    options.update(cs_fullres_options(ps, source))
    return ps, options


def as_rgba(image):
    if image.shape[-3] == 4:
        return image
    return torch.cat((image, torch.ones_like(image[..., :1, :, :])), dim=-3)


def image_file(images, filename):
    as_rgba(images).movedim(-3, -1).contiguous().cpu().numpy().astype("<f4", copy=False).tofile(filename)


def draw_sequence(images, settings, fast=False, space=1, temporal=False, fp=True):
    n, _, h, w = images.shape
    ps, options = compile_program(w, h, fast, space, temporal)
    if fp:
        options["GPURUN_FLOAT_INPUT"] = "1"
    if not temporal and (n != 1 or len(settings) != 1):
        raise ValueError("The spatial draw accepts one frame")
    if n != len(settings):
        raise ValueError("There must be one update per frame")
    with tempfile.TemporaryDirectory() as scratch:
        src, out, updates = (Path(scratch) / name for name in ("in.f32", "out.f32", "settings.cb"))
        image_file(images, src)
        controls, frame, ms = settings[0]
        args = (*bindings(controls), f"i{frame}", ms) if temporal else bindings(controls)[:-1]
        if temporal and n > 1:
            with updates.open("wb") as f:
                for controls, frame, ms in settings:
                    f.write(struct.pack("<i5fifIf6I", controls.preset, controls.strength, controls.stability,
                                        controls.grain, controls.margin, controls.floor, controls.debug,
                                        controls.temporal, frame, ms, *([0] * 6)))
            options.update(GPURUN_FRAMES=str(n), GPURUN_CB_UPDATES=str(updates))
        try:
            run_checked([RUNNER, ps, src, w, h, out, *args], env=runner_env(options))
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(exc.stderr) from exc
        result = np.fromfile(out, dtype="<f4").reshape(n, h, w, 4)
    return torch.from_numpy(result).movedim(-1, 1).to(images.device)


def time_gpu(w, h, controls=Controls(), fast=False, temporal=False, source=None, iters=120):
    ps, options = compile_program(w, h, fast, 1, temporal)
    if source is not None:
        options["GPURUN_TIMING_INPUT"] = str(source)
    args = (*bindings(controls), "i0", 16.667) if temporal else bindings(controls)[:-1]
    return float(run_checked([RUNNER, ps, "--time", w, h, iters, *args], env=runner_env(options)))


def calibration_inputs(w, h):
    generator = torch.Generator(device="cpu").manual_seed(64503)
    r = torch.rand((1, 4, h, w), generator=generator).to(DEV)
    pattern = r.clone()
    pattern[:, :3] = gauss_blur(r[:, :3], 0.8)
    pattern[:, :3, :h // 4, w // 3:2 * w // 3] = r.new_tensor((1.0, 0.0, 0.22)).view(1, 3, 1, 1)
    flat = torch.ones_like(r) * 0.41
    return [r, pattern, flat]


def validate():
    cases = []
    controls = (Controls(), Controls(preset=2), Controls(preset=5),
                Controls(strength=0), Controls(strength=3, stability=0, margin=0.20, floor=0.05),
                Controls(debug=1), Controls(debug=2), Controls(debug=3), Controls(debug=4), Controls(debug=5))
    for w, h in ((131, 97), (1, 17)):
        imgs = calibration_inputs(w, h)
        for fast in (False, True, 2):
            for space in (1, 2, 3, 4):
                image = imgs[0 if w == 1 else 1].clone()
                if space == 2:
                    image[:, :3] = 20 * image[:, :3] - 4
                    if w > 1:
                        image[0, :3, 0, 0] = image.new_tensor((float("nan"), float("inf"), -float("inf")))
                elif space in (3, 4):
                    image[:, :3] = encode_hdr(image[:, :3].pow(3) * 0.22, space)
                floor = 2e-4 if space == 3 else (0.002 if space == 2 else 1e-5)
                for params in controls:
                    actual = draw_sequence(image, [(params, 1, 16.7)], fast, space)
                    reference = spatial(image, params, fast, space)
                    assert torch.isfinite(actual).all(), (w, h, fast, space, params)
                    assert torch.equal(actual[:, 3], image[:, 3]), (w, h, fast, space, params)
                    d = (actual - reference).abs()
                    # The regional multiplier is read through hardware bilinear filtering, whose arithmetic is
                    # not bit-exact (about 0.2% of the multiplier on the tested GPU), so the allowance scales
                    # with the largest correction in the case. Fixed-strength cases below stay at 1e-5.
                    change = torch.nan_to_num(reference[:, :3] - torch.nan_to_num(image[:, :3], 0, 0, 0), 0, 0, 0).abs().max().item()
                    allowed = floor + 3e-3 * change
                    if params.debug >= 4:  # noise-floor and limiter views show regional quantities read through hardware bilinear: one 8-bit code
                        allowed = max(allowed, (2 if params.debug == 5 else 1) / 255)  # view 5 is a ratio of two tiny values in near-flat pixels
                    cases.append({"mode": "spatial", "width": w, "height": h, "space": space, "fast": fast,
                                  "control": vars(params), "max_abs": d.max().item(), "mean_abs": d.mean().item(),
                                  "allowed": allowed})
                    assert cases[-1]["max_abs"] <= allowed, cases[-1]

    # ACUITY_ADAPTIVE=2: regional strength as well (three stats passes, P5 86c3f70d algorithm).
    import candidate_ref
    saved = candidate_ref.ADAPTIVE
    candidate_ref.ADAPTIVE = 2
    try:
        image = calibration_inputs(131, 97)[1]
        for fast in (False, True, 2):
            for params in (Controls(), Controls(preset=2), Controls(strength=4, stability=0)):
                actual = draw_sequence(image, [(params, 1, 16.7)], fast, 1)
                reference = spatial(image, params, fast, 1)
                d = (actual - reference).abs()
                allowed = 1e-5 + 3e-3 * (reference[:, :3] - image[:, :3]).abs().max().item()
                cases.append({"mode": "spatial regional", "width": 131, "height": 97, "space": 1, "fast": fast,
                              "control": vars(params), "max_abs": d.max().item(), "mean_abs": d.mean().item(),
                              "allowed": allowed})
                assert cases[-1]["max_abs"] <= allowed, cases[-1]
    finally:
        candidate_ref.ADAPTIVE = saved

    # ACUITY_ADAPTIVE=0 reproduces the fixed-strength shader (60aeb21 algorithm).
    saved = candidate_ref.ADAPTIVE
    candidate_ref.ADAPTIVE = 0
    try:
        image = calibration_inputs(131, 97)[1]
        for fast in (False, True, 2):
            for params in (Controls(), Controls(preset=2)):
                actual = draw_sequence(image, [(params, 1, 16.7)], fast, 1)
                d = (actual - spatial(image, params, fast, 1)).abs()
                cases.append({"mode": "spatial fixed", "width": 131, "height": 97, "space": 1, "fast": fast,
                              "control": vars(params), "max_abs": d.max().item(), "mean_abs": d.mean().item()})
                assert cases[-1]["max_abs"] <= 1e-5, cases[-1]
    finally:
        candidate_ref.ADAPTIVE = saved

    for fast, space in ((False, 1), (True, 1), (False, 2), (True, 3), (False, 4)):
        src, base, flat = calibration_inputs(73, 55)
        blends = [0.0, 0.02, 0.04, 0.03, 0.05, 0.04, 0.01, 0.02, 0.06, 0.01, 0.06, 0.08]
        clip = torch.cat([torch.lerp(base, src, blend) for blend in blends])
        clip[5] = flat
        if space == 1:
            clip = q8(clip)
        elif space == 2:
            clip[:, :3] = clip[:, :3] * 5 - 1.0
        else:
            clip[:, :3] = encode_hdr(clip[:, :3].square() * 0.1, space)
        opts = Controls()
        changed = replace(opts, strength=.43)
        debug = replace(opts, debug=2)
        settings = [(setting, frame, ms) for setting, frame, ms in zip(
            (opts, opts, opts, changed, changed, changed, changed, changed, opts, debug, opts, opts),
            (0, 1, 2, 3, 4, 5, 19, 20, 21, 22, 23, 24), (16.7, 16.7, 33.3, 16.7, 16.7, 10, 11, 8, 8, 16.7, 16.7, 8))]
        actual = draw_sequence(clip, settings, fast, space, True, fp=space != 1)
        reference = torch.cat(ref_sequence(clip.split(1), settings, fast, space))
        assert torch.isfinite(actual).all(), (fast, space)
        alpha_actual, alpha_input = actual[:, 3], clip[:, 3]
        alpha_error = (alpha_actual - alpha_input).abs().max().item()
        if space == 1:
            # Hardware UNORM decoding may differ from division by 255 in the last float bit.
            assert torch.equal((255 * alpha_actual).round(), (255 * alpha_input).round()), (fast, space)
            assert alpha_error <= torch.finfo(torch.float32).eps / 2, (fast, space, alpha_error)
        else:
            assert torch.equal(alpha_actual, alpha_input), (fast, space)
        d = (actual - reference).abs()
        debug_frames = [i for i, (control, _, _) in enumerate(settings) if control.debug == 2]
        image_frames = [i for i in range(len(settings)) if i not in debug_frames]
        image_error = d[image_frames].max().item()
        confidence_error = d[debug_frames].max().item()
        cases.append({"mode": "two pass", "width": 73, "height": 55, "frames": len(settings),
                      "space": space, "fast": fast, "max_abs": d.max().item(), "mean_abs": d.mean().item(),
                      "alpha_max_abs": alpha_error, "image_max_abs": image_error,
                      "confidence_debug_max_abs": confidence_error})
        tolerance = 0.002 if space == 2 else 0.0003
        assert image_error < tolerance, cases[-1]
        # The confidence debug view shows a truncated FP16 value in [0, 1].
        assert confidence_error <= torch.finfo(torch.float16).eps / 2, cases[-1]
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = validate()
    write_json(args.output, rows)
    for mode in ("spatial", "two pass"):
        subset = [row for row in rows if row["mode"] == mode]
        print(mode, len(subset), {space: max(row["max_abs"] for row in subset if row["space"] == space)
                                  for space in (1, 2, 3, 4)}, flush=True)


if __name__ == "__main__":
    main()
