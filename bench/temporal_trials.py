"""Compare correction history with measured motion and explicit history rejection events."""
import argparse
import json
import math
from pathlib import Path

import torch
import torch.nn.functional as F

from benchmark_spatial import write_json
from common import DEV, q8
from methods import taps
from restoration_metrics import gradient, interior
from shader_ref import acuity_delta, luma
from spatial_models import MODELS, restore
from temporal_data import SCENARIOS, make_sequence

ROOT = Path(__file__).resolve().parent


def prepare_frame(x, sharpness, model_name, params):
    if model_name == "original":
        c, delta, _, up, down, span = acuity_delta(x, strength=sharpness)
    else:
        local_params = {**params, **{key: params[key] * sharpness for key in ("cross", "diag", "outer")}}
        _, delta, _, up, down = restore(x, local_params, MODELS[model_name], diagnostics=True)
        c = luma(x)
        pad = F.pad(c, (1,) * 4, mode="replicate")
        span = F.max_pool2d(pad, 3, 1) + F.max_pool2d(-pad, 3, 1)
    t = taps(c, 1)
    n, w, e, s = t(0, -1), t(-1, 0), t(1, 0), t(0, 1)
    mean = (c + n + w + e + s) * 0.2
    return c, delta, up, down, span, mean, 0.5 * (e - w), 0.5 * (s - n)


def spatial_frames(sequence, model_name, params):
    strength = 1.0
    prepared = []
    for x, change in zip(sequence.frames, sequence.changes, strict=True):
        if change:
            strength = 0.35
        prepared.append(prepare_frame(x, strength, model_name, params))
    return prepared


def run(sequence, prepared, mode, half_life=0.046, clamp_scale=0.16, threshold=0.35):
    history, outputs = None, []
    dt = 1 / sequence.fps
    for x, info, changed in zip(sequence.frames, prepared, sequence.changes, strict=True):
        c, ratio_delta, up, down, span, mean, gx, gy = info
        delta = ratio_delta
        if mode == "legacy" and history is None:
            history = tuple(torch.zeros_like(c) for _ in range(5))
        if history is not None and (mode == "legacy" or not changed):
            prev, correction, old_mean, old_gx, old_gy = history
            diff = (c - prev).abs()
            if mode in ("legacy", "cross"):
                neighbors = taps(diff, 1)
                diff = torch.maximum(diff, torch.maximum(
                    torch.maximum(neighbors(-1, 0), neighbors(1, 0)),
                    torch.maximum(neighbors(0, -1), neighbors(0, 1))))
            else:
                diff = torch.maximum(diff, 1.35 * (mean - old_mean).abs())
                if mode == "descriptor-gradient":
                    diff = torch.maximum(diff, 0.75 * torch.maximum((gx - old_gx).abs(), (gy - old_gy).abs()))
            if mode == "legacy":
                w = 0.75 * (1 - diff / ((span + 0.001) * 0.35)).clamp(0, 1)
                delta = torch.lerp(delta, correction, w)
            else:
                # Limit both fractional variation and an absolute exposure change.
                tolerance = (0.002 + threshold * span).clamp(max=0.07)
                match = (1 - diff / tolerance).clamp(0, 1)
                w = torch.exp2(-dt / (half_life * match + 1e-6))
                radius = (0.0015 + clamp_scale * span).clamp(max=0.032)
                correction = delta + (correction - delta).clamp(-radius, radius)
                delta = torch.lerp(delta, correction, w)
            delta = torch.maximum(torch.minimum(delta, up), -down)
        if mode != "spatial":
            history = tuple(t.half().float() for t in (c, delta, mean, gx, gy))
            delta = history[1]
        outputs.append(q8(x + delta))
    return outputs


def region_mean(x, mask):
    x, mask = interior(x, 8), interior(mask, 8)
    return x.masked_select(mask).mean().item() if mask.any() else None


def errors(outputs, spatial, sequence, lp):
    y = [luma(frame) for frame in outputs]
    truth = [luma(frame) for frame in sequence.truth]
    err = [a - b for a, b in zip(y, truth, strict=True)]
    correction = [a - luma(b) for a, b in zip(y, sequence.frames, strict=True)]
    flicker, compensated, correction_change, trails, recovery, edge, perceptual = [], [], [], [], [], [], []
    prior_event = None
    for i in range(1, len(y)):
        valid = sequence.valid[i]
        flicker.append(interior((err[i] - err[i - 1]).abs(), 8).mean().item())
        warp = sequence.warp_previous[i]
        align = lambda value: F.grid_sample(value, warp, padding_mode="border", align_corners=False)
        stable = region_mean((err[i] - align(err[i - 1])).abs(), valid)
        variation = region_mean((correction[i] - align(correction[i - 1])).square(), valid)
        if stable is not None:
            compensated.append(stable)
            correction_change.append(variation)
        dx, dy = gradient(interior(err[i], 8))
        edge.append((0.5 * (dx.square().mean() + dy.square().mean())).sqrt().item())
        if lp is not None and i % max(1, len(y) // 6) == 0:
            perceptual.append(lp(2 * interior(outputs[i], 8) - 1,
                                 2 * interior(sequence.truth[i], 8) - 1).mean().item())
        residual = (y[i] - luma(spatial[i])).abs()
        event = sequence.events[i]
        trail = region_mean(residual, event)
        if trail is not None:
            trails.append(trail)
        if prior_event is not None:
            remaining = F.grid_sample(prior_event.float(), warp, mode="nearest", align_corners=False).bool()
            lag = region_mean(residual, remaining & ~event)
            if lag is not None:
                recovery.append(lag)
        prior_event = event

    def scaled_mean(samples, factor=1000.0):
        return factor * sum(samples) / len(samples) if samples else None

    return {"flicker": scaled_mean(flicker), "motion_compensated": scaled_mean(compensated),
            "correction_rms": math.sqrt(sum(correction_change) / len(correction_change)) * 1000 if correction_change else None,
            "gradient_rmse": scaled_mean(edge), "lpips": scaled_mean(perceptual, 1),
            "trails": scaled_mean(trails), "recovery": scaled_mean(recovery)}


OPTIONS = {"spatial": ("spatial",), "legacy": ("legacy",), "cross": ("cross",),
           "descriptor": ("descriptor",), "descriptor-gradient": ("descriptor-gradient",),
           "descriptor-short": ("descriptor", 0.028), "descriptor-long": ("descriptor", 0.075),
           "descriptor-tight": ("descriptor", 0.046, 0.08, 0.28)}


@torch.inference_mode()
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("train", "val", "test"), default="val")
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--size", type=int, default=192)
    parser.add_argument("--fps", type=int, nargs="+", default=(60,))
    parser.add_argument("--scenarios", nargs="+", choices=SCENARIOS, default=SCENARIOS)
    parser.add_argument("--modes", nargs="+", choices=OPTIONS, default=list(OPTIONS))
    parser.add_argument("--model", choices=("original", *MODELS), default="original")
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--skip-lpips", action="store_true")
    args = parser.parse_args()
    if args.model != "original" and args.checkpoint is None:
        parser.error("a spatial checkpoint is required for the candidate")
    params = (json.loads(args.checkpoint.read_text())["parameters"][args.model]
              if args.checkpoint else {})
    lp = None
    if not args.skip_lpips:
        import lpips

        lp = lpips.LPIPS(net="alex", verbose=False).to(DEV).eval()
    report = {}
    for fps in args.fps:
        for name in args.scenarios:
            sequence = make_sequence(name, args.split, fps, args.count, args.size)
            frames = spatial_frames(sequence, args.model, params)
            spatial = run(sequence, frames, "spatial")
            rows = {"input": errors(sequence.frames, spatial, sequence, lp)}
            for mode in args.modes:
                restored = run(sequence, frames, *OPTIONS[mode])
                rows[mode] = errors(restored, spatial, sequence, lp)
            report[f"{name}/{fps}"] = rows
            print(f"{name:16s} {fps:3d} FPS " + " ".join(
                f"{key} {value['motion_compensated']:.2f}/{value['gradient_rmse']:.1f}"
                for key, value in rows.items()), flush=True)
            write_json(args.output, {"model": args.model, "split": args.split, "sources": args.count,
                                     "size": args.size, "cases": report})


if __name__ == "__main__":
    main()
