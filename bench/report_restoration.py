"""Build the frozen evaluation report and per-variant statistics from measured results."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from benchmark_spatial import family_means
from restoration_metrics import distribution, paired_ci
from select_settings import acutance, score, summary_score
from time_restoration import settings

FAMILIES = ("sharp", "blur", "upscale", "noise", "alias")
PRESETS = {"mild": ("blur/mild", "blur/taa", "upscale/lanczos75"),
           "heavy": ("blur/severe", "blur/anisotropic", "blur/box"),
           "up67": ("upscale/bilinear67", "upscale/lanczos75", "upscale/bicubic77"),
           "up50": ("upscale/bilinear50", "upscale/bicubic58"),
           "noise": ("noise/grain", "noise/luminance", "noise/stochastic", "noise/chroma", "noise/specular")}


def table(headings, rows):
    return [
        "| " + " | ".join(headings) + " |",
        "|" + "|".join("---" for _ in headings) + "|",
        *("| " + " | ".join(map(str, row)) + " |" for row in rows),
        "",
    ]


def mean_family(rows, metric, family):
    return float(family_means(rows, metric)[family].mean())


def overall(rows, metric):
    return float(np.mean([mean_family(rows, metric, family) for family in FAMILIES[1:]]))


def midpoint(rows, keys, metric="lpips"):
    return float(np.mean([rows[key][metric] for key in keys]))


def role_names(roles, kind):
    return [(name, settings(record).name) for name, record in roles["candidate"].items()] + [
        (name, settings(options[kind]).name) for name, options in roles["native"].items()
    ]


def statistics_file(path, spatial):
    columns = ["setting", "scenario", "metric", "mean", "median", "p05", "p95", "min", "max"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, columns)
        writer.writeheader()
        for spec, scenarios in spatial["results"].items():
            for scenario, metrics in scenarios.items():
                for metric, samples in metrics.items():
                    writer.writerow({"setting": spec, "scenario": scenario, "metric": metric,
                                     **distribution(samples)})


def spatial_section(spatial, roles):
    results = spatial["results"]
    base = results["Input"]
    modes = [("Input", "Input"), *role_names(roles, "global")]
    main_methods = [settings(row).name for row in roles["candidate"].values()]
    hq = results[main_methods[0]]
    meta = spatial["metadata"]
    text = [
        "## Held-out BSDS500",
        "",
        f"The test contains {len(meta['source_ids'])} distinct source images and {len(meta['scenarios'])} input variants "
        f"per source. All {len(results)} settings were fixed before the test images were opened. Metrics use aligned "
        "native-resolution SDR crops with an 8-pixel inset. Four-group means give blur, upscale, noise and aliasing "
        "equal weight. The composite loss uses the development weights and separately penalizes changes to sharp images.",
        "",
        "### Training-selected operating points",
        "",
    ]
    rows = []
    for method, spec in modes:
        r = results[spec]
        rows.append((spec, *(f"{mean_family(r, 'lpips', f):.4f}" for f in FAMILIES),
                     f"{overall(r, 'dists'):.4f}", f"{overall(r, 'ms_ssim'):.4f}",
                     f"{overall(r, 'psnr'):.2f}", f"{summary_score(r, base):.4f}"))
    text.extend(table(("Setting", "Sharp LPIPS ↓", "Blur ↓", "Upscale ↓", "Noise ↓", "Alias ↓",
                       "DISTS ↓", "MS-SSIM ↑", "PSNR ↑ dB", "Composite ↓"), rows))
    text.extend(["### Benchmarked defaults", ""])
    rows = []
    for _, spec in role_names(roles, "default"):
        r = results[spec]
        rows.append((spec, *(f"{mean_family(r, 'lpips', f):.4f}" for f in FAMILIES),
                     f"{summary_score(r, base):.4f}"))
    text.extend(table(("Setting", "Sharp LPIPS ↓", "Blur ↓", "Upscale ↓", "Noise ↓", "Alias ↓", "Composite ↓"), rows))

    text.extend(["### Texture-gain-matched operating points", "",
                 "Each native setting was picked on training images by proximity to Acuity HQ's band-pass texture gain. "
                 "The gains reported below are measured on the held-out images. This is an objective acutance proxy.", ""])
    rows = []
    for _, spec in role_names(roles, "matched"):
        r = results[spec]
        rows.append((spec, f"{acutance(r, base):+.2f}", f"{overall(r, 'lpips'):.4f}",
                     f"{overall(r, 'gradient_rmse'):.2f}", f"{overall(r, 'chroma_rmse'):.2f}"))
    text.extend(table(("Setting", "Texture gain dB", "LPIPS ↓", "Gradient error ↓", "Chroma error ↓"), rows))

    text.extend(["### Training-selected specialists", "",
                 "Each column uses that method's training-selected setting for the indicated family. "
                 "The Acuity HQ row gives the single frozen default for comparison.", ""])
    rows = [("Acuity HQ", *(f"{mean_family(hq, 'lpips', family):.4f}" for family in FAMILIES[1:]))]
    for method, entries in roles["native"].items():
        cells = []
        for family in FAMILIES[1:]:
            spec = settings(entries[family])
            values = spec.name[len(method) + 1:]
            cells.append(f"{mean_family(results[spec.name], 'lpips', family):.4f} ({values})")
        rows.append((method, *cells))
    text.extend(table(("Method", "Blur LPIPS ↓", "Upscale ↓", "Noise ↓", "Alias ↓"), rows))

    text.extend(["### Paired uncertainty", "",
                 "The entries are Acuity HQ minus the training-selected challenger. The 95% percentile intervals "
                 "resample source images with all variants from each source kept together. Negative LPIPS differences favor Acuity.", ""])
    estimates = family_means(hq, "lpips")
    rows = []
    for method, spec in modes:
        if method in ("Input", "Acuity HQ", "Acuity Fast"):
            continue
        challenger = family_means(results[spec], "lpips")
        cells = []
        for family in FAMILIES:
            diff = estimates[family] - challenger[family]
            lo, hi = paired_ci(diff)
            cells.append(f"{diff.mean():+.4f} [{lo:+.4f}, {hi:+.4f}]")
        rows.append((method, *cells))
    text.extend(table(("Challenger", "Sharp", "Blur", "Upscale", "Noise", "Alias"), rows))

    text.extend(["### Preset checks", "", "These variants are the prespecified development targets for each preset.", ""])
    rows = []
    for label, preset in roles["presets"].items():
        spec = settings(preset).name
        keys = PRESETS[label]
        rows.append((label, spec, f"{midpoint(hq, keys):.4f}", f"{midpoint(results[spec], keys):.4f}",
                     f"{score(hq, base, keys):.4f}", f"{score(results[spec], base, keys):.4f}"))
    text.extend(table(("Preset", "Setting", "Default LPIPS ↓", "Preset LPIPS ↓", "Default loss ↓", "Preset loss ↓"), rows))

    text.extend(["### Reference-guided oracle", "",
                 "The oracle chooses among the frozen settings of a method separately for each source and input variant, "
                 "using reference LPIPS. These values bound the selection gain available within this shortlist.", ""])
    configs = {method: {spec} for method, spec in modes if method != "Input"}
    for method, entries in roles["native"].items():
        configs[method].update(settings(row).name for row in entries.values())
    configs["Acuity HQ"].update(settings(row).name for row in roles["presets"].values())
    rows = []
    for method, specs in configs.items():
        family_values = []
        for family in FAMILIES[1:]:
            variants = [key for key in base if key.startswith(family + "/")]
            values = np.array([[results[spec][key]["lpips"] for key in variants] for spec in specs])
            family_values.append(float(values.min(axis=0).mean()))
        rows.append((method, len(specs), *(f"{value:.4f}" for value in family_values)))
    text.extend(table(("Method", "Settings", "Blur ↓", "Upscale ↓", "Noise ↓", "Alias ↓"), rows))
    text.extend(["[Per-variant metric distributions](test_statistics.csv) · [Per-image data](test_spatial.json) · "
                 "[Family distributions](test_spatial_summary.json) · [Full images, crops and worst cases](figures)", ""])
    return text


def probe_section(probes, roles):
    rows = []
    for _, spec in [("Input", "Input"), *role_names(roles, "global")]:
        data = probes[spec]
        edge, noise = data["edges"], data["noise"]
        avg = lambda key: float(np.mean([sample[key] for sample in edge]))
        peak = lambda kind: max(sample["gain"] for sample in noise if sample["kind"] == kind)
        rows.append((spec, f"{avg('width_px'):.2f}", f"{max(r['overshoot_pct'] for r in edge):.2f}",
                     f"{max(r['undershoot_pct'] for r in edge):.2f}", f"{avg('ring_rms_pct'):.2f}",
                     f"{avg('halo_width_px'):.2f}", f"{peak('luma'):.3f}×", f"{peak('chroma'):.3f}×",
                     f"{data['ramp_changed_percent']:.1f}%"))
    return [
        "## Controlled edge, texture and noise probes", "",
        *table(("Setting", "Mean width px", "Max overshoot %", "Max undershoot %", "Ringing RMS %",
                "Halo width px", "Luma noise peak", "Chroma noise peak", "Ramp changed"), rows),
        "[Probe data](test_probes.json) · [Edge profile](figures/edge_profile.png) · "
        "[Low-contrast texture response](figures/texture_response.png)", "",
    ]


def spatial_frontier(spatial, timing):
    results = spatial["results"]
    measures = timing["measurements"]
    final_size = measures[next(reversed(measures))]
    points = [(spec, times["median_ms"], summary_score(results[spec], results["Input"]))
              for spec, times in final_size.items() if spec in results]
    frontier = []
    best = np.inf
    for spec, ms, error in sorted(points, key=lambda point: (point[1], point[2])):
        if error < best:
            frontier.append((spec, ms, error))
            best = error
    return points, frontier


def performance_section(spatial, timing):
    results = spatial["results"]
    measures = timing["measurements"]
    widths = list(measures)
    _, frontier = spatial_frontier(spatial, timing)
    frontier_names = {spec for spec, _, _ in frontier}
    rows = []
    final_size = measures[widths[-1]]
    for spec in sorted(final_size, key=lambda name: final_size[name]["median_ms"]):
        e = summary_score(results[spec], results["Input"]) if spec in results else None
        cells = [f"{measures[width][spec]['median_ms']:.3f}" for width in widths]
        rows.append((spec, *cells, f"{e:.4f}" if e is not None else "—", "Yes" if spec in frontier_names else "—"))
    return [
        "## Measured quality and GPU cost", "",
        f"{timing['adapter']} ran the complete techniques through {timing['api']} at RGBA8 SDR precision. "
        f"Each timing uses {timing['repeats']} interleaved repeats of {timing['draws_per_query']} draws per query on "
        "the same native-scale tile. Times are GPU timestamps. Host game integration costs are outside this measurement.",
        "",
        *table(("Setting", *(width + " ms" for width in widths), "Composite ↓", "4K spatial frontier"), rows),
        "A spatial operating point is on the measured frontier if none of the timed operating points gives both lower "
        "cost and lower error. The temporal techniques have a separate motion objective below.", "",
        "[Timestamp samples](gpu_timing.json) · [4K spatial Pareto plot](figures/pareto_4k.png)", "",
    ]


def performance_plot(spatial, timing, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path.parent.mkdir(parents=True, exist_ok=True)
    points, frontier = spatial_frontier(spatial, timing)
    _, x, y = zip(*points)
    names, front_x, front_y = zip(*frontier)
    fig, ax = plt.subplots(figsize=(8.5, 4.5), layout="constrained")
    ax.scatter(x, y, color="#626c7a", label="Timed settings")
    ax.plot(front_x, front_y, "-o", color="#215a9e", label="Spatial frontier")
    for i, (name, ms, loss) in enumerate(zip(names, front_x, front_y)):
        label = name.rsplit(" ", 1)[0]
        ax.annotate(label, (ms, loss), xytext=(4, 8 + 10 * (i % 2)), textcoords="offset points", fontsize=9)
    ax.set(xscale="log", xlabel="4K GPU time (ms, log scale)", ylabel="Composite loss (lower is better)",
           title="Held-out restoration quality and GPU time")
    ax.grid(alpha=0.19)
    ax.legend(frameon=False, loc="upper right")
    fig.savefig(path, dpi=170)
    plt.close(fig)


def motion_section(motion):
    text = [
        "## Native temporal results", "",
        "Motion-compensated flicker measures the change in reconstruction error after warping by the known synthetic "
        "motion. Flicker, gradient error and event residuals use units of 1/1000 normalized luma. Trails measure the "
        "difference from the corresponding spatial technique in event regions.", "",
    ]
    modes = ("Input", "Acuity spatial", "Acuity temporal", "Acuity fast", "Original spatial", "Original temporal",
             "RCAS", "AMD CAS", "ReShade CAS", "NIS", "LumaSharpen", "AdaptiveSharpen")
    rows = []
    for mode in modes:
        for fps in (30, 60, 120):
            cases = [values[mode] for label, values in motion.items() if label.endswith("/" + str(fps))]
            if not cases:
                continue
            values = [float(np.mean([case[key] for case in cases if case[key] is not None]))
                      for key in ("motion_compensated", "flicker", "correction_rms", "gradient_rmse", "lpips")]
            rows.append((mode, fps, *(f"{v:.3f}" for v in values[:4]), f"{values[4]:.4f}"))
    text.extend(table(("Mode", "FPS", "Motion-comp. flicker ↓", "Flicker ↓", "Correction change RMS",
                       "Gradient error ↓", "LPIPS ↓"), rows))
    rows = []
    for label, values in motion.items():
        if not label.endswith("/60"):
            continue
        current, old = values["Acuity temporal"], values["Original temporal"]
        cell = lambda x: f"{x:.3f}" if x is not None else "—"
        rows.append((label.split("/")[0], cell(values["Input"]["motion_compensated"]),
                     cell(values["Acuity spatial"]["motion_compensated"]), cell(current["motion_compensated"]),
                     cell(old["motion_compensated"]), cell(current["trails"]), cell(old["trails"]),
                     " / ".join(cell(v) for v in current.get("carryover_0_1_2_4", [])) or "—"))
    text.extend(table(("60 FPS sequence", "Input", "Acuity spatial", "Acuity temporal", "Original temporal",
                       "Acuity trail", "Original trail", "Acuity carryover at frames 0/1/2/4"), rows))
    text.extend(["[Per-sequence metrics](test_motion.json) · [Side-by-side motion and difference videos](motion)", ""])
    return text


def rendered_section(rendered):
    text = [
        "## External rendered video pairs", "",
        "The scored frames come from pinned Intel CGVQD pairs with a clean aligned reference. Four positions in each "
        "sequence were selected by fixed fractions of its duration. The test uses native 384-pixel crops.", "",
    ]
    rows = []
    for family in sorted({case["category"] for case in rendered.values() if "scores" in case}):
        cases = [case["scores"] for case in rendered.values() if case.get("category") == family]
        for method in cases[0]:
            avg = lambda key: np.mean([val for case in cases for val in case[method][key]])
            rows.append((family, len(cases), method, f"{avg('lpips'):.4f}", f"{avg('dists'):.4f}",
                         f"{avg('ms_ssim'):.4f}", f"{avg('psnr'):.2f}"))
    text.extend(table(("CGVQD category", "Pairs", "Method", "LPIPS ↓", "DISTS ↓", "MS-SSIM ↑", "PSNR ↑ dB"), rows))
    skipped = sorted(key for key, case in rendered.items() if "error" in case)
    if skipped:
        text.extend([f"{len(skipped)} pairs were flagged by the recorded alignment or size checks.", ""])
    text.extend(["[Frame-level metrics and pairing metadata](test_rendered.json)", ""])
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    directory = args.directory
    load = lambda name: json.loads((directory / name).read_text(encoding="utf-8"))
    roles, spatial = load("validation_shortlist_roles.json"), load("test_spatial.json")
    timing = load("gpu_timing.json")
    lines = ["# Acuity frozen evaluation", ""]
    lines.extend(spatial_section(spatial, roles))
    lines.extend(probe_section(load("test_probes.json"), roles))
    lines.extend(performance_section(spatial, timing))
    lines.extend(motion_section(load("test_motion.json")))
    lines.extend(rendered_section(load("test_rendered.json")))
    (directory / "RESULTS.md").write_text("\n".join(lines), encoding="utf-8")
    statistics_file(directory / "test_statistics.csv", spatial)
    performance_plot(spatial, timing, directory / "figures" / "pareto_4k.png")


if __name__ == "__main__":
    main()
