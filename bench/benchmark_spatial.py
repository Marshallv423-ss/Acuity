"""Spatial comparison of upstream GPU implementations with source-level reporting."""
import argparse
import json
from pathlib import Path

import numpy as np
import torch

from common import DEV, q8
from native_baselines import DEFAULTS, Setting, batch, sweep
from restoration_data import degrade, load_sources, scenarios, source_paths
from restoration_metrics import ImageMetrics, distribution, paired_ci

ROOT = Path(__file__).resolve().parent
CORE = {"native", "mild", "moderate", "severe", "taa", "bilinear67", "bicubic58", "lanczos75", "luminance", "chroma", "subpixel"}


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def datasets(split, count, core=False):
    paths = source_paths(split, count)
    truth = load_sources(paths)
    ids = [p.stem for p in paths]
    selected = [(family, name) for family, name in scenarios() if not core or name in CORE]
    # Degrade once. Keep the atlas contents on CPU between methods to bound GPU memory.
    inputs = [(family, name, degrade(truth, family, name, ids, split).cpu()) for family, name in selected]
    return ids, truth, inputs


def evaluate(filter_fn, truth, inputs, metrics, max_atlas=48):
    n = len(truth)
    rows = {}
    for offset in range(0, len(inputs), max(1, max_atlas // n)):
        cases = inputs[offset:offset + max(1, max_atlas // n)]
        packed = torch.cat([x for _, _, x in cases]).to(truth.device)
        output = torch.cat([q8(filter_fn(group)) for group in packed.split(max_atlas)])
        for (family, name, _), out in zip(cases, output.split(n), strict=True):
            per_metric = {}
            for p, g in zip(out.split(8), truth.split(8), strict=True):
                for key, values in metrics.score(p, g).items():
                    per_metric.setdefault(key, []).extend(values)
            rows[f"{family}/{name}"] = per_metric
    return rows


def family_means(rows, key):
    families = {}
    for case, metrics in rows.items():
        families.setdefault(case.split("/")[0], []).append(metrics[key])
    return {family: np.mean(variants, axis=0) for family, variants in families.items()}


def table_line(rows):
    values = family_means(rows, "lpips" if "lpips" in next(iter(rows.values())) else "detail_rmse")
    return "  ".join(f"{family} {source_scores.mean():.4f}" for family, source_scores in values.items())


def summarize(data):
    value = {}
    for name, rows in data["results"].items():
        metrics = next(iter(rows.values())).keys()
        value[name] = {}
        for metric in metrics:
            value[name][metric] = {}
            for family, estimates in family_means(rows, metric).items():
                summary = distribution(estimates)
                if name != "Input" and "Input" in data["results"]:
                    baseline = family_means(data["results"]["Input"], metric)[family]
                    summary["difference_vs_input_ci95"] = paired_ci(estimates - baseline)
                value[name][metric][family] = summary
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("train", "val", "test"), required=True)
    parser.add_argument("--count", type=int)
    parser.add_argument("--core", action="store_true")
    parser.add_argument("--plain", action="store_true", help="Pixel and structure metrics only")
    parser.add_argument("--no-dists", action="store_true")
    parser.add_argument("--sweep", action="store_true")
    parser.add_argument("--selected", type=Path, help="JSON list of native Setting descriptions frozen before test")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.count is not None and args.count < 1:
        parser.error("--count must be positive")
    if args.split == "test" and not args.selected:
        parser.error("test requires a frozen --selected file")
    if args.selected:
        configs = [Setting(item["method"], tuple(item["values"]), item.get("default", False))
                   for item in json.loads(args.selected.read_text(encoding="utf-8"))]
    else:
        configs = sweep() if args.sweep else DEFAULTS
    ids, truth, inputs = datasets(args.split, args.count, args.core)
    meta = {"split": args.split, "source_ids": ids, "scenarios": [f"{a}/{b}" for a, b, _ in inputs],
            "perception": not args.plain, "dists": not args.plain and not args.no_dists,
            "normalization": "q8 SDR, native 256px central crop, 8px excluded perimeter"}
    data = {"metadata": meta, "results": {}}
    if args.output.exists():
        data = json.loads(args.output.read_text(encoding="utf-8"))
        if data["metadata"] != meta:
            raise ValueError("Output metadata differs, choose a separate file")
    metrics = ImageMetrics(DEV, perception=meta["perception"], dists=meta["dists"])
    for spec in configs:
        if spec.name in data["results"]:
            continue
        rows = evaluate(lambda x: batch(spec, x), truth, inputs, metrics)
        data["results"][spec.name] = rows
        write_json(args.output, data)
        print(f"{spec.name:31s} {table_line(rows)}", flush=True)
    write_json(args.output.with_name(args.output.stem + "_summary.json"), summarize(data))


if __name__ == "__main__":
    main()
