"""Run native shaders over held-out motion, with measured input flicker and history trails."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import struct
import subprocess
import tempfile

import numpy as np
import torch

from benchmark_spatial import write_json
from candidate_gpu import draw_sequence, image_file
from candidate_ref import Controls
from common import DEV, q8
from make_comparison_figures import panel
from native_baselines import RUNNER, Setting, batch, program, run_checked, runner_env
from shader_ref import luma
from temporal_data import SCENARIOS, make_sequence
from temporal_trials import errors
from time_restoration import settings


def candidate_controls(spec):
    strength, stability, grain, margin = spec.values
    return Controls(strength=strength, stability=stability, grain=grain, margin=margin)


def candidate(sequence, spec, reset_at=None):
    opts = candidate_controls(spec)
    updates = []
    for i, change in enumerate(sequence.changes):
        if change:
            opts = replace(opts, strength=0.35 * opts.strength)
        frame_no = i + (10 if reset_at is not None and i >= reset_at else 0)
        updates.append((opts, frame_no, 1000.0 / sequence.fps))
    src = torch.stack(sequence.frames).transpose(0, 1)
    restore = [draw_sequence(clip, updates, spec.method == "Acuity Fast", 1, temporal=True, fp=False)
               for clip in src]
    return list(q8(torch.stack(restore).transpose(0, 1)[:, :, :3]).unbind())


def original(sequence):
    route = Setting("Original Acuity temporal", (1.0,))
    src = torch.stack(sequence.frames).transpose(0, 1)
    frames, _, h, w = src[0].shape
    ps, args, options = program(route, w, h)
    results = []
    with tempfile.TemporaryDirectory() as d:
        source, out, uniforms = (Path(d) / name for name in ("orig.f32", "out.f32", "updates.cb"))
        strength = 1.0
        with uniforms.open("wb") as f:
            for changed in sequence.changes:
                if changed:
                    strength = 0.35
                f.write(struct.pack("<i6fi8I", 0, strength, 0.90, 0, 0.75, 0.015, 0, 0, *([0] * 8)))
        opts = {**options, "GPURUN_FRAMES": str(frames), "GPURUN_CB_UPDATES": str(uniforms)}
        for image in src:
            image_file(image, source)
            run_checked([RUNNER, ps, source, w, h, out, *args], env=runner_env(opts))
            rgba = np.fromfile(out, dtype="<f4").reshape(frames, h, w, 4)
            results.append(torch.from_numpy(rgba).permute(0, 3, 1, 2).to(DEV))
    return list(q8(torch.stack(results).transpose(0, 1)[:, :, :3]).unbind())


def spatial(sequence, spec):
    src = torch.stack(sequence.frames)
    n, b, c, h, w = src.shape
    breaks = next((i for i, changed in enumerate(sequence.changes) if changed), n)
    before = q8(batch(spec, src[:breaks].reshape(-1, c, h, w))).reshape(breaks, b, c, h, w)
    if breaks == n:
        return list(before.unbind())
    if spec.method in ("Acuity HQ", "Acuity Fast", "Acuity Lite", "Original Acuity"):
        after = Setting(spec.method, (0.35 * spec.values[0], *spec.values[1:]))
    else:
        after = spec
    last = q8(batch(after, src[breaks:].reshape(-1, c, h, w))).reshape(n - breaks, b, c, h, w)
    return list(torch.cat((before, last)).unbind())


def video(path, sequence, renders):
    from PIL import Image, ImageDraw

    n, _, h, w = sequence.frames[0].shape
    labels = ("Reference", "Input", "Acuity spatial", "Acuity temporal", "Original temporal", "Temporal error")
    pad, title = 8, 22
    width = (w + pad) * 3 + pad
    height = (h + pad + title) * 2 + pad
    with subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pixel_format", "rgb24",
                           "-video_size", f"{width}x{height}", "-framerate", str(sequence.fps), "-i", "-",
                           "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "16", "-movflags", "+faststart", str(path)],
                          stdin=subprocess.PIPE) as encoder:
        for i, img in enumerate(sequence.frames):
            temporal = renders["Acuity temporal"][i]
            ref = sequence.truth[i]
            if i == 0:
                error = torch.zeros_like(ref[:, :1])
            else:
                old_t = renders["Acuity temporal"][i - 1]
                old_ref = sequence.truth[i - 1]
                error = luma(temporal - old_t - (ref - old_ref))
            tiles = (ref, img, renders["Acuity spatial"][i], temporal, renders["Original temporal"][i],
                     0.5 + 10 * error)
            canvas = Image.new("RGB", (width, height), "#171b22")
            text = ImageDraw.Draw(canvas)
            for j, (key, pixels) in enumerate(zip(labels, tiles, strict=True)):
                x0 = pad + j % 3 * (w + pad)
                y0 = pad + j // 3 * (h + pad + title)
                text.text((x0, y0 + 2), key, fill="#e7eef8")
                canvas.paste(panel(pixels[0]), (x0, y0 + title))
            encoder.stdin.write(canvas.tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("ffmpeg failed")


@torch.inference_mode()
def assess(roles, split, rates, scenarios, output, visuals, count, size):
    import lpips

    lp = lpips.LPIPS(net="alex", verbose=False).eval().to(DEV)
    hq = settings(roles["candidate"]["Acuity HQ"])
    fast = settings(roles["candidate"]["Acuity Fast"])
    orig = settings(roles["native"]["Original Acuity"]["default"])
    baselines = {name: settings(row["matched"]) for name, row in roles["native"].items() if name != "Original Acuity"}
    report = {}
    if output.exists():
        report = json.loads(output.read_text(encoding="utf-8"))
    for fps in rates:
        for name in scenarios:
            key = f"{name}/{fps}"
            if key in report:
                continue
            sequence = make_sequence(name, split, fps, count=count, size=size)
            hq_spatial = spatial(sequence, hq)
            orig_spatial = spatial(sequence, orig)
            frames = {"Input": sequence.frames, "Acuity spatial": hq_spatial,
                      "Acuity temporal": candidate(sequence, hq), "Acuity fast": spatial(sequence, fast),
                      "Original spatial": orig_spatial, "Original temporal": original(sequence)}
            frames.update({label: spatial(sequence, spec) for label, spec in baselines.items()})
            out = {}
            for method, rendered in frames.items():
                ref = orig_spatial if method == "Original temporal" else hq_spatial if method == "Acuity temporal" else rendered
                out[method] = errors(rendered, ref, sequence, lp)
            if name in ("cut", "exposure", "settings"):
                event = len(sequence.frames) // 2
                reset = candidate(sequence, hq, reset_at=event)
                base = frames["Acuity temporal"]
                out["Acuity temporal"]["carryover_0_1_2_4"] = [
                    1000 * luma(base[event + d] - reset[event + d]).abs().mean().item()
                    for d in (0, 1, 2, 4) if event + d < len(reset)]
            report[key] = out
            if visuals and fps == 60 and name in ("jitter", "foliage", "specular_shadow", "disocclusion", "cut"):
                video(visuals / f"{name}.mp4", sequence, frames)
            write_json(output, report)
            print(key, "MC error", f"{out['Acuity spatial']['motion_compensated']:.3f} -> "
                                  f"{out['Acuity temporal']['motion_compensated']:.3f}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roles", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--visuals", type=Path)
    parser.add_argument("--split", choices=("val", "test"), default="test")
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--size", type=int, default=160)
    parser.add_argument("--fps", nargs="+", type=int, default=[30, 60, 120])
    parser.add_argument("--scenarios", nargs="+", choices=SCENARIOS, default=SCENARIOS)
    args = parser.parse_args()
    if args.visuals:
        args.visuals.mkdir(parents=True, exist_ok=True)
    assess(json.loads(args.roles.read_text(encoding="utf-8")), args.split, args.fps, args.scenarios,
           args.output, args.visuals, args.count, args.size)
