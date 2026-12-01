"""Analytic step, thin-texture, ramp and noise measurements for native shaders."""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import torch

from benchmark_spatial import write_json
from common import DEV, gauss_blur, q8
from native_baselines import DEFAULTS, Setting, batch
from shader_ref import luma


def grid(size):
    coords = torch.arange(size, device=DEV, dtype=torch.float32) + 0.5 - 0.5 * size
    return torch.meshgrid(coords, coords, indexing="ij")


def steps(size=176):
    y, x = grid(size)
    designs = [(angle, sigma, low, high)
               for angle in (5, 33, 47) for sigma in (0.55, 0.90, 1.20)
               for low, high in ((0.2, 0.8), (0.43, 0.52))]
    imgs, lines = [], []
    for angle, sigma, low, high in designs:
        t = math.radians(angle)
        distance = x * math.cos(t) + y * math.sin(t)
        intensities = low + (high - low) * (0.5 + 0.5 * torch.erf(distance / (math.sqrt(2.0) * sigma)))
        imgs.append(intensities.expand(3, -1, -1))
        lines.append(distance)
    return designs, torch.stack(lines), q8(torch.stack(imgs))


def profile(line, distance, bin_size=0.125, width=7.0):
    roi = (distance.abs() <= width) & (torch.arange(line.shape[0], device=line.device)[:, None] > 20)
    roi &= torch.arange(line.shape[0], device=line.device)[:, None] < line.shape[0] - 20
    n = round(2 * width / bin_size) + 1
    sorted_bins = ((distance[roi] + width) / bin_size + 0.5).long()
    count = torch.bincount(sorted_bins, minlength=n)
    sums = torch.bincount(sorted_bins, weights=line[roi].double(), minlength=n)
    valid = count > 0
    return ((torch.arange(n, device=line.device)[valid] * bin_size - width).cpu().numpy(),
            (sums[valid] / count[valid]).cpu().numpy())


def measure_edge(y, d, design):
    angle, sigma, low, high = design
    x, p = profile(y, d)
    limit = high - low
    # Compare to plateaus represented in the input's 8-bit encoding.
    low, high = round(low * 255) / 255, round(high * 255) / 255
    reference = low + (high - low) * (0.5 + 0.5 * np.array([math.erf(xi / (math.sqrt(2) * 0.30)) for xi in x]))
    eps = max(0.5 / 255.0, 0.01 * limit)
    ringing = np.maximum(np.where(x >= 0, p - high, low - p), 0)
    outside = np.abs(x) > 1.0
    levels = np.maximum.accumulate(p)
    left, right = np.interp([low + (high - low) * part for part in (0.1, 0.9)], levels, x)
    return {"angle": angle, "blur_sigma": sigma, "step": limit,
            "width_px": float(right - left), "overshoot_pct": float(max(0, p.max() - high) / limit * 100),
            "undershoot_pct": float(max(0, low - p.min()) / limit * 100),
            "ring_rms_pct": float(np.sqrt(np.mean(ringing[outside] ** 2)) / limit * 100),
            "halo_width_px": float(np.sum((ringing > eps) & outside) * 0.125),
            "edge_rmse_pct": float(np.sqrt(np.mean((p - reference)**2)) / limit * 100),
            "distance_px": x.tolist(), "values": p.tolist(), "reference": reference.tolist()}


def noise_probes(size=144):
    generator = torch.Generator(device="cpu").manual_seed(10615)
    result = []
    for level in (0.12, 0.48, 0.80):
        for sigma in (0.008, 0.025):
            shared = torch.randn((1, 1, size, size), generator=generator).to(DEV)
            rgb = torch.randn((1, 3, size, size), generator=generator).to(DEV)
            for kind, perturbation in (("luma", shared.expand_as(rgb)), ("chroma", rgb - luma(rgb))):
                result.append((kind, level, sigma, q8(level + sigma * perturbation)[0]))
    return result


def signal_std(input, fn):
    return fn(input[None])[..., 8:-8, 8:-8].flatten(2).std(dim=-1).mean().item()


def texture_probes(size=160):
    y, x = grid(size)
    rows, waves, reference = [], [], []
    for cycles in (0.05, 0.10, 0.18, 0.26, 0.36, 0.46):
        for diag in (False, True):
            wave = torch.cos(2 * torch.pi * cycles * (x + y if diag else x))
            waves.append(wave)
            panel = q8(0.48 + 0.036 * wave.expand(3, -1, -1))
            reference.append(panel)
            rows.append((cycles, "diagonal" if diag else "horizontal"))
    truth = torch.stack(reference)
    return rows, torch.stack(waves), truth, q8(gauss_blur(truth, 0.78))


def amplitude(outputs, waves):
    imgs = luma(outputs)[:, 0, 8:-8, 8:-8]
    w = waves[:, 8:-8, 8:-8]
    img_mean = imgs.mean(dim=(-1, -2), keepdim=True)
    return ((imgs - img_mean) * w).mean(dim=(-1, -2)) / w.square().mean(dim=(-1, -2))


def run_probes(configs):
    designs, lines, edge_src = steps()
    noise = noise_probes()
    texture, waves, target, tex_src = texture_probes()
    noise_src = torch.stack([row[-1] for row in noise])
    texture_target = amplitude(target, waves)
    _, ramp_x = grid(176)
    ramp = q8((0.16 + (ramp_x + 88) * (0.62 / 176)).expand(1, 3, -1, -1))
    reports = {}
    for spec in configs:
        edge = luma(q8(batch(spec, edge_src)))[:, 0]
        noise_out = q8(batch(spec, noise_src))
        tex_out = q8(batch(spec, tex_src))
        ramp_out = q8(batch(spec, ramp))
        nstats = []
        for (kind, level, sigma, noisy), restored in zip(noise, noise_out, strict=True):
            fn = luma if kind == "luma" else lambda rgb: (rgb - luma(rgb))[:, (0, 2)]
            ratio = signal_std(restored, fn) / max(1e-8, signal_std(noisy, fn))
            nstats.append({"kind": kind, "level_code": level, "sigma_code": sigma, "gain": ratio})
        amplitudes = (amplitude(tex_out, waves) / texture_target).cpu().tolist()
        reports[spec.name] = {
            "edges": [measure_edge(y, d, design) for y, d, design in zip(edge, lines, designs, strict=True)],
            "noise": nstats,
            "texture": [{"cycles_per_pixel_axis": cycle, "orientation": dr, "reference_amplitude_ratio": a}
                        for (cycle, dr), a in zip(texture, amplitudes, strict=True)],
            "ramp_changed_percent": 100 * (ramp_out[..., 8:-8, 8:-8] != ramp[..., 8:-8, 8:-8]).float().mean().item(),
        }
        agg = reports[spec.name]
        print(spec.name, "edge-error%", round(float(np.mean([r["edge_rmse_pct"] for r in agg["edges"]])), 3),
              "max luma noise gain", round(max(n["gain"] for n in nstats if n["kind"] == "luma"), 3), flush=True)
    return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selected", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    specs = DEFAULTS
    if args.selected:
        specs = [Setting(row["method"], tuple(row["values"]), row.get("default", False))
                 for row in json.loads(args.selected.read_text(encoding="utf-8"))]
    write_json(args.output, run_probes(specs))
