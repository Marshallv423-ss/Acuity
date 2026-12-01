"""Render full-source comparisons, native crops and diagnostic panels from a frozen evaluation."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import torch
import torch.nn.functional as F

from candidate_ref import Controls, analyze
from common import DEV
from native_baselines import Setting, draw
from restoration_data import degrade, load_sources, source_paths
from shader_ref import luma
from time_restoration import settings


def panel(image):
    data = image.detach().clamp(0, 1).mul(255).round().byte()
    if data.shape[0] == 1:
        data = data.expand(3, -1, -1)
    return Image.fromarray(data.permute(1, 2, 0).cpu().numpy())


def montage(output, columns, images, scale=1, footer=None):
    extended = len(images) % columns
    w, h = next(iter(images.values())).size
    w, h = int(w * scale), int(h * scale)
    cols = columns
    rows = len(images) // cols + bool(extended)
    pad, title = 10, 27
    canvas = Image.new("RGB", (cols * (w + pad) + pad, rows * (h + title + pad) + pad + (30 if footer else 0)), "#171b22")
    label = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("segoeui.ttf", 15)
    except OSError:
        font = ImageFont.load_default(size=15)
    for i, (name, tile) in enumerate(images.items()):
        x, y = pad + (i % cols) * (w + pad), pad + (i // cols) * (h + title + pad)
        label.text((x, y + 3), name, fill="#e3e7ef", font=font)
        canvas.paste(tile.resize((w, h), Image.Resampling.NEAREST), (x, y + title))
    if footer:
        label.text((pad, canvas.height - 28), footer, fill="#b5bfd1", font=font)
    canvas.save(output)


def choose_cases(data, roles):
    results = data["results"]
    candidate = settings(roles["candidate"]["Acuity HQ"]).name
    reference = settings(roles["native"]["NIS"]["upscale"]).name
    groups = [("median_blur", "blur/moderate", reference, False),
              ("median_upscale", "upscale/bilinear50", reference, False),
              ("alias_loss", "alias/subpixel", settings(roles["native"]["Original Acuity"]["alias"]).name, True),
              ("noise_loss", "noise/luminance", settings(roles["native"]["NIS"]["noise"]).name, True),
              ("sharp", "sharp/native", settings(roles["native"]["ReShade CAS"]["default"]).name, False)]
    for label, case, opposite, worst in groups:
        differences = np.array(results[candidate][case]["lpips"]) - np.array(results[opposite][case]["lpips"])
        i = int(np.argmax(differences) if worst else np.abs(differences - np.median(differences)).argmin())
        yield label, case, data["metadata"]["source_ids"][i], float(differences[i]), opposite


def comparisons(source, degraded, specs):
    pictures = {"Reference": source, "Degraded": degraded}
    for title, spec in specs:
        pictures[title] = draw(spec, degraded)[:3]
    return pictures


def best_crop(source, degraded, size=68):
    error = (luma(source.unsqueeze(0)) - luma(degraded.unsqueeze(0))).abs()
    if error.max() < 1e-8:
        y = luma(source.unsqueeze(0))
        error = (y - F.avg_pool2d(F.pad(y, (1,) * 4, mode="replicate"), 3, 1)).abs()
    scores = F.avg_pool2d(error[..., 12:-12, 12:-12], size, stride=4)[0, 0]
    row, col = divmod(int(scores.argmax()), scores.shape[-1])
    y, x = 12 + 4 * row, 12 + 4 * col
    return slice(y, y + size), slice(x, x + size)


@torch.inference_mode()
def render(data, roles, output):
    split = data["metadata"]["split"]
    paths = {p.stem: p for p in source_paths(split)}
    candidate = settings(roles["candidate"]["Acuity HQ"])
    labels = {"Original Acuity": "Original", "RCAS": "RCAS", "AMD CAS": "AMD CAS", "ReShade CAS": "RS CAS",
              "NIS": "NIS", "LumaSharpen": "Luma", "AdaptiveSharpen": "Adaptive"}
    native = {method: [settings(x) for x in entries.values()] for method, entries in roles["native"].items()}
    manifest = []
    for label, case, ident, gap, comparison in choose_cases(data, roles):
        spec_list = [("Acuity HQ", candidate), ("Fast", settings(roles["candidate"]["Acuity Fast"]))]
        for method, entries in roles["native"].items():
            shown = next((spec for spec in native[method] if spec.name == comparison), settings(entries["global"]))
            spec_list.append((labels[method], shown))
        family, variation = case.split("/")
        source_path = paths[ident]
        with Image.open(source_path) as img:
            full = torch.from_numpy(np.asarray(img.convert("RGB")).copy()).permute(2, 0, 1).to(DEV).float() / 255
        full_input = degrade(full[None], family, variation, [ident], split)[0]
        pictures = comparisons(full, full_input, spec_list)
        montage(output / f"{label}_full.png", 3, {k: panel(v) for k, v in pictures.items()},
                footer=f"{case} · BSDS500 {ident} · full source")
        source = load_sources([source_path])
        degraded = degrade(source, family, variation, [ident], split)
        pictures = comparisons(source[0], degraded[0], spec_list)
        yr, xr = best_crop(source[0], degraded[0])
        crop = {key: panel(image[:, yr, xr]) for key, image in pictures.items()}
        montage(output / f"{label}_native.png", 3, crop, footer="Native 68 × 68 px")
        montage(output / f"{label}_enlarged.png", 3, crop, scale=3, footer="Same crop enlarged 3×")
        cand, prev = pictures["Acuity HQ"], pictures["Original"]
        strength, stability, grain, margin = candidate.values
        _, correction, confidence, *_ = analyze(degraded, Controls(strength=strength, stability=stability,
                                                                     grain=grain, margin=margin))
        d_source = luma((cand - source[0])[None])
        d_prior = luma((prev - source[0])[None])
        diagnostic = {"Acuity error": d_source * 6.25 + 0.5, "Original error": d_prior * 6.25 + 0.5,
                      "Correction": correction * 6.25 + 0.5, "Blur confidence": confidence}
        montage(output / f"{label}_diagnostics.png", 4, {k: panel(v[0, :, yr, xr]) for k, v in diagnostic.items()}, scale=3,
                footer="Errors and correction share the ±0.08 luma scale. Mid-gray is zero.")
        manifest.append({"case": case, "source": ident, "crop_xy": [xr.start, yr.start],
                         "panel_settings": {title: spec.name for title, spec in spec_list},
                         "comparison": comparison, "Acuity_minus_comparison_lpips": gap})
    (output / "selection.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def plots(probes, roles, output):
    selected = [roles["candidate"]["Acuity HQ"], roles["candidate"]["Acuity Fast"]]
    selected += [roles["native"][method]["global"] for method in ("Original Acuity", "RCAS", "AMD CAS", "NIS")]
    keys = [settings(row).name for row in selected]
    chosen = ["Input", *keys]
    fig, ax = plt.subplots(figsize=(8.5, 4.5), layout="constrained")
    for spec in chosen:
        edge = next(row for row in probes[spec]["edges"] if row["angle"] == 5 and row["blur_sigma"] == 0.9 and row["step"] > 0.5)
        ax.plot(edge["distance_px"], edge["values"], label=spec.split(" 0.")[0])
    ax.plot(edge["distance_px"], edge["reference"], "k--", label="Reference")
    ax.set(xlabel="Signed distance from edge (px)", ylabel="SDR luma", title="Response to a blurred slanted edge")
    ax.grid(alpha=0.15)
    ax.legend(frameon=False, ncols=2, fontsize=8)
    fig.savefig(output / "edge_profile.png", dpi=170)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(8.5, 4.5), layout="constrained")
    for spec in chosen:
        values = [point for point in probes[spec]["texture"] if point["orientation"] == "horizontal"]
        ax.plot([point["cycles_per_pixel_axis"] for point in values],
                [point["reference_amplitude_ratio"] for point in values], marker="o", label=spec.split(" 0.")[0])
    ax.axhline(1, ls="--", c="k", alpha=0.6)
    ax.set(xlabel="Cycles per pixel", ylabel="Recovered amplitude / reference", title="Low-contrast texture response")
    ax.legend(frameon=False, ncols=2, fontsize=8)
    ax.grid(alpha=0.15)
    fig.savefig(output / "texture_response.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--roles", type=Path, required=True)
    parser.add_argument("--probes", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    roles = json.loads(args.roles.read_text(encoding="utf-8"))
    render(json.loads(args.results.read_text(encoding="utf-8")), roles, args.output)
    plots(json.loads(args.probes.read_text(encoding="utf-8")), roles, args.output)
