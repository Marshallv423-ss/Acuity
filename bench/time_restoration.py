"""Interleaved hardware timestamps for the full D3D11 techniques."""
import argparse
import json
from pathlib import Path
import random
import statistics
import subprocess
import tempfile

import torch

from benchmark_spatial import write_json
from candidate_gpu import image_file, time_gpu
from candidate_ref import Controls
from native_baselines import Setting, time
from restoration_data import load_sources, source_paths


def settings(record):
    return Setting(record["method"], tuple(record["values"]), record.get("default", False))


def photograph_tile(width, height):
    source = load_sources(source_paths("val", 20), 256, device="cpu")
    rows = (height + 255) // 256
    cols = (width + 255) // 256
    positions = torch.arange(rows * cols) % len(source)
    return (source[positions].reshape(rows, cols, 3, 256, 256)
            .permute(2, 0, 3, 1, 4).reshape(3, rows * 256, cols * 256))[:, :height, :width].contiguous()


def benchmark(roles, repeat, iterations):
    candidates = [settings(row) for row in roles["candidate"].values()]
    standards = [settings(row[key]) for row in roles["native"].values() for key in ("default", "global")]
    legacy_temporal = Setting("Original Acuity temporal", (1.0,))
    names = list(dict.fromkeys([*candidates, *standards, legacy_temporal]))
    compare = [(item, False, item.name) for item in names]
    compare += [(item, True, item.name + " temporal") for item in candidates]
    rng = random.Random(9176)
    device = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"],
                            capture_output=True, text=True, check=True).stdout.strip()
    document = {"adapter": device, "api": "D3D11", "output": "RGBA8 SDR",
                "source": "Native-scale BSDS500 validation photo tiles, static",
                "repeats": repeat, "draws_per_query": iterations, "measurements": {}}
    for width, height in ((1920, 1080), (2560, 1440), (3840, 2160)):
        timing = {label: [] for _, _, label in compare}
        with tempfile.TemporaryDirectory() as d:
            filename = Path(d) / "source.f32"
            image_file(photograph_tile(width, height), filename)
            for _ in range(repeat):
                rng.shuffle(compare)
                for spec, temporal, label in compare:
                    if temporal:
                        st, protection, grain, margin = spec.values
                        control = Controls(strength=st, stability=protection, grain=grain, margin=margin)
                        value = time_gpu(width, height, control, spec.method == "Acuity Fast",
                                         temporal=True, source=filename, iters=iterations)
                    else:
                        value = time(spec, width, height, iterations, filename)
                    timing[label].append(value)
        document["measurements"][f"{width}x{height}"] = {
            label: {"median_ms": statistics.median(x), "samples_ms": x} for label, x in timing.items()}
        print(f"{width}×{height}", ", ".join(f"{k} {statistics.median(v):.3f} ms" for k, v in timing.items()), flush=True)
    return document


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roles", type=Path, required=True)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--iterations", type=int, default=120)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    roles = json.loads(args.roles.read_text(encoding="utf-8"))
    write_json(args.output, benchmark(roles, args.repeat, args.iterations))
