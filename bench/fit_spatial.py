"""Fit restoration coefficients on the train split and compare ablations on validation."""
import argparse
import json
from pathlib import Path

import lpips
import numpy as np
import torch

from benchmark_spatial import datasets, evaluate, family_means, table_line, write_json
from common import DEV
from restoration_data import FAMILIES
from restoration_metrics import ImageMetrics, gradient, mean_square
from shader_ref import acuity_shader, luma
from spatial_models import MODELS, PARAMETERS, evaluate as apply_model, features, restore

ROOT = Path(__file__).resolve().parent
SEED = 64031


def parameter_values(raw):
    return {key: lo + (hi - lo) * value.sigmoid()
            for value, (key, (lo, hi, _)) in zip(raw, PARAMETERS.items(), strict=True)}


def initial_values(device):
    normalized = [(start - lo) / (hi - lo) for lo, hi, start in PARAMETERS.values()]
    return torch.tensor(normalized, device=device).logit()


def edge_rmse(x):
    dx, dy = gradient(luma(x))
    return (0.5 * (mean_square(dx) + mean_square(dy)) + 2.5e-7).sqrt()


def image_rmse(x):
    return (mean_square(x) + 2.5e-7).sqrt()


def train_split(count):
    ids, truth, inputs = datasets("train", count)
    names_by_family = {family: [] for family in FAMILIES}
    for index, (family, _, _) in enumerate(inputs):
        names_by_family[family].append(index)
    truth = truth.cpu()
    return ids, truth, [item[2] for item in inputs], names_by_family


def fit(model, dataset, steps, batch_size, seed, sharp_weight, lp, perceptual_weight):
    _, reference, degraded, groups = dataset
    raw = initial_values(DEV).requires_grad_()
    optimizer = torch.optim.Adam([raw], lr=0.055)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, steps, eta_min=0.008)
    rng = np.random.default_rng(seed)
    family_weights = np.array([0.20, 0.28, 0.20, 0.24, 0.08])
    family_weights[0] *= sharp_weight
    family_weights /= family_weights.sum()
    size = 96
    for step in range(steps):
        family = rng.choice(list(groups), p=family_weights)
        variant = rng.choice(groups[family])
        deg_parts, ref_parts = [], []
        for i in rng.choice(len(reference), size=batch_size, replace=False):
            y, x = rng.integers(4, reference.shape[-1] - size - 4, size=2)
            deg_parts.append(degraded[variant][i, :, y:y + size, x:x + size])
            ref_parts.append(reference[i, :, y:y + size, x:x + size])
        x, gt = (torch.stack(items).to(DEV) for items in (deg_parts, ref_parts))
        y = apply_model(x, features(x, model.radius, model.estimator), parameter_values(raw), model)
        out, ref, inp = [a[..., 3:-3, 3:-3] for a in (y, gt, x)]
        base = inp - ref
        error = out - ref
        rgb = (image_rmse(error) / (image_rmse(base) + 0.018)).mean()
        edge = (edge_rmse(error) / (edge_rmse(base) + 0.015)).mean()
        loss = (1 - perceptual_weight) * (0.507 * rgb + 0.493 * edge)
        if lp is not None:
            with torch.no_grad():
                percept_base = lp(2 * inp - 1, 2 * ref - 1)
            percept = lp(2 * out - 1, 2 * ref - 1)
            loss = loss + perceptual_weight * (percept / (percept_base + 0.045)).mean()
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        schedule.step()
    return {key: float(value.detach()) for key, value in parameter_values(raw).items()}


def validation_risk(rows, inputs, sharp_weight=1):
    """Lower is better. Balance family-level error rather than weighting data variants by count."""
    total = 0
    for key, weight, floor in (("luma_rmse", 0.29, 11), ("gradient_rmse", 0.31, 12),
                               ("lpips", 0.28, 0.045), ("chroma_rmse", 0.12, 8)):
        estimate = family_means(rows, key)
        reference = family_means(inputs, key)
        weights = {"sharp": sharp_weight, "blur": 1.6, "upscale": 1.2, "noise": 1.3, "alias": 0.7}
        errors = [(weights[family], value.mean() / (reference[family].mean() + floor))
                  for family, value in estimate.items()]
        total += weight * sum(w * error for w, error in errors) / sum(w for w, _ in errors)
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=420)
    parser.add_argument("--train-count", type=int, default=56)
    parser.add_argument("--val-count", type=int, default=24)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--sharp-weight", type=float, default=1)
    parser.add_argument("--perceptual-weight", type=float, default=0.25)
    parser.add_argument("--models", nargs="+", choices=MODELS, default=list(MODELS))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    # Keep convolution kernel choices and patch draws repeatable.
    torch.manual_seed(args.seed)
    torch.backends.cudnn.benchmark = False
    data = train_split(args.train_count)
    val_ids, truth, degraded = datasets("val", args.val_count, core=True)
    lp = lpips.LPIPS(net="alex", verbose=False).to(DEV).eval().requires_grad_(False)
    metrics = ImageMetrics(DEV, dists=False)
    metadata = {"train_ids": data[0], "val_ids": val_ids, "steps": args.steps, "seed": args.seed,
                "batch_size": args.batch_size, "sharp_weight": args.sharp_weight}
    if args.perceptual_weight != 0.25:
        metadata["perceptual_weight"] = args.perceptual_weight
    state = {"metadata": metadata, "parameters": {}, "results": {}}
    if args.output.exists():
        state = json.loads(args.output.read_text(encoding="utf-8"))
        if state["metadata"] != metadata:
            parser.error("output has different metadata")
    jobs = {"Input": lambda x: x}
    jobs.update({f"Original {s}": lambda x, strength=s: acuity_shader(x, strength=strength)
                 for s in (0.4, 0.65, 1.0, 1.4, 2.0)})
    for name, fn in jobs.items():
        if name not in state["results"]:
            state["results"][name] = evaluate(fn, truth, degraded, metrics)
    print("Validation reference", flush=True)
    for name in jobs:
        rows = state["results"][name]
        print(f"{name:14s} risk {validation_risk(rows, state['results']['Input']):.4f} | {table_line(rows)}", flush=True)
    for name in args.models:
        if name not in state["parameters"]:
            print(f"Fitting {name}", flush=True)
            state["parameters"][name] = fit(MODELS[name], data, args.steps, args.batch_size,
                                            args.seed, args.sharp_weight, lp, args.perceptual_weight)
            write_json(args.output, state)
        if name not in state["results"]:
            fn = lambda x: restore(x, state["parameters"][name], MODELS[name])
            state["results"][name] = evaluate(fn, truth, degraded, metrics)
            write_json(args.output, state)
        rows = state["results"][name]
        print(f"{name:14s} risk {validation_risk(rows, state['results']['Input']):.4f} | {table_line(rows)}", flush=True)


if __name__ == "__main__":
    main()
