"""Search Acuity settings and shortlist upstream configurations on development images."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path

import numpy as np

from benchmark_spatial import datasets, evaluate, family_means, write_json
from candidate_ref import Controls, spatial
from common import DEV
from native_baselines import DEFAULTS, Setting, sweep
from restoration_metrics import ImageMetrics


def mean_metric(result, cases, name):
    return np.mean([result[case][name] for case in cases])


def score(result, reference, cases):
    """Paired compound loss, with all scales fixed before the final test."""
    weights = (("lpips", 0.53, 0.035), ("gradient_rmse", 0.22, 9.0),
               ("luma_rmse", 0.18, 8.0), ("chroma_rmse", 0.07, 8.0))
    return sum(weight * mean_metric(result, cases, metric) / (mean_metric(reference, cases, metric) + floor)
               for metric, weight, floor in weights)


def summary_score(result, reference):
    families = {family: [k for k in result if k.startswith(family + "/")] for family in family_means(result, "lpips")}
    fidelity_weights = {"blur": 0.31, "upscale": 0.29, "noise": 0.31, "alias": 0.09}
    visual = sum(weight * score(result, reference, families[family]) for family, weight in fidelity_weights.items())
    native = result["sharp/native"]
    preserve = 0.65 * (np.mean(native["lpips"]) / 0.07) + 0.35 * (np.mean(native["gradient_rmse"]) / 45)
    return visual + 0.16 * preserve


def acutance(result, reference):
    """RMS of band-pass luma contrast as the strength-matching proxy."""
    cases = [case for case in result if case.startswith(("blur/", "upscale/"))]
    return float(mean_metric(result, cases, "texture_db") - mean_metric(reference, cases, "texture_db"))


def candidate_configs():
    plain = [(s, b, 0.0, 0.0) for s in (0.55, 0.68, 0.8, 0.9, 1.0, 1.15, 1.35, 1.6, 1.85)
             for b in (0.62, 0.73, 0.82)]
    noise = [(s, b, g, 0.0) for s in (0.85, 1.1, 1.4) for b in (0.82, 0.90) for g in (0.006, 0.015)]
    margin = [(s, 0.73, 0.0, m) for s in (0.9, 1.2, 1.45, 1.7, 2.0) for m in (0.012, 0.025)]
    return tuple(plain + noise + margin)


def tune(count, output, split):
    ids, truth, inputs = datasets(split, count)
    metadata = {"split": split, "source_ids": ids, "scenarios": [f"{a}/{b}" for a, b, _ in inputs]}
    data = {"metadata": metadata, "results": {}}
    if output.exists():
        data = json.loads(output.read_text(encoding="utf-8"))
        if data["metadata"] != metadata:
            raise ValueError("Tuning metadata differs")
    metrics = ImageMetrics(DEV, dists=False)
    if "Input" not in data["results"]:
        data["results"]["Input"] = evaluate(lambda x: x, truth, inputs, metrics)
    for method, fast in (("Acuity HQ", False), ("Acuity Fast", True)):
        for values in candidate_configs():
            config = Setting(method, values)
            if config.name not in data["results"]:
                controls = Controls(strength=values[0], stability=values[1], grain=values[2], margin=values[3])
                data["results"][config.name] = evaluate(lambda x: spatial(x, controls, fast), truth, inputs, metrics)
                write_json(output, data)
            risk = summary_score(data["results"][config.name], data["results"]["Input"])
            print(f"{config.name:42s} {risk:.5f}", flush=True)
    return data


def choose(candidate, standards):
    data = candidate["results"]
    base = data["Input"]
    native = standards["results"]
    native_base = native["Input"]
    if standards["metadata"]["source_ids"] != candidate["metadata"]["source_ids"]:
        raise ValueError("Candidate and baseline candidates must use the same original training images")
    select_shared = lambda result: {case: result[case] for case in native_base}
    common_base = select_shared(base)
    configs = [Setting(method, values) for method in ("Acuity HQ", "Acuity Fast") for values in candidate_configs()]
    general = sorted(configs, key=lambda v: summary_score(select_shared(data[v.name]), common_base))
    best = {method: next(v for v in general if v.method == method) for method in ("Acuity HQ", "Acuity Fast")}
    presets = {
        "mild": ("blur/mild", "blur/taa", "upscale/lanczos75"),
        "heavy": ("blur/severe", "blur/anisotropic", "blur/box"),
        "up67": ("upscale/bilinear67", "upscale/lanczos75", "upscale/bicubic77"),
        "up50": ("upscale/bilinear50", "upscale/bicubic58"),
        "noise": ("noise/grain", "noise/luminance", "noise/stochastic", "noise/chroma", "noise/specular"),
    }
    chosen = {k: min((s for s in general if s.method == "Acuity HQ"),
                     key=lambda s: score(data[s.name], base, cases) +
                     0.05 * mean_metric(data[s.name], ("sharp/native",), "lpips") / 0.07)
              for k, cases in presets.items()}
    target = acutance(select_shared(data[best["Acuity HQ"].name]), common_base)
    selection = {}
    fallback = sweep()
    for default in DEFAULTS[1:]:
        group = [setting for setting in fallback if setting.method == default.method and setting.name in native]
        if not group:
            raise ValueError(f"No entries from the native sweep for {default.method}")
        operating = min(group, key=lambda s: summary_score(native[s.name], native_base))
        matched = min(group, key=lambda s: abs(acutance(native[s.name], native_base) - target))
        family_best = {}
        for family in ("blur", "upscale", "noise", "alias"):
            cases = [case for case in native_base if case.startswith(family + "/")]
            family_best[family] = min(group, key=lambda s: score(native[s.name], native_base, cases))
        selection[default.method] = {"default": default, "global": operating, "matched": matched, **family_best}
    chosen_baselines = list(dict.fromkeys([DEFAULTS[0], *best.values(), *chosen.values(),
                                           *(item for row in selection.values() for item in row.values())]))
    return chosen_baselines, {"candidate": best, "presets": chosen, "native": selection, "target_texture_gain_db": target}


def setting_dict(obj):
    return asdict(obj) if isinstance(obj, Setting) else obj


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("train", "val"), default="train")
    parser.add_argument("--count", type=int, default=12)
    parser.add_argument("--tuning", type=Path, required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--shortlist", type=Path, required=True)
    args = parser.parse_args()
    candidates = tune(args.count, args.tuning, args.split)
    standards = json.loads(args.native.read_text(encoding="utf-8"))
    shortlisted, info = choose(candidates, standards)
    write_json(args.shortlist, [setting_dict(x) for x in shortlisted])
    args.shortlist.with_name(args.shortlist.stem + "_roles.json").write_text(
        json.dumps(info, default=setting_dict, indent=2) + "\n", encoding="utf-8")
    print({k: v.name for k, v in info["candidate"].items()}, flush=True)
    print({k: v.name for k, v in info["presets"].items()}, flush=True)


if __name__ == "__main__":
    main()
