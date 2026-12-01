"""Assess pinned CGVQD video pairs locally with frozen native shaders."""
import argparse
import csv
import json
from pathlib import Path
import re
import subprocess

import cv2
import numpy as np
import torch

from native_baselines import Setting

from benchmark_spatial import write_json
from common import DEV, q8
from native_baselines import EXT, batch
from prepare_restoration_data import download
from restoration_metrics import ImageMetrics
from time_restoration import settings

RELEASE = "https://github.com/IntelLabs/cgvqm/releases/download/cgvqd_v0.1.0/"
DIGESTS = {
    "cgvqd.zip.001": "ac48c3a1d12c189b0b1798f20ca4ff632791f7d063e6caaf5ad6b1a873fcd137",
    "cgvqd.zip.002": "00d90170a4b98ebe6c8b08956631e3d1a4860bda729126030401ba48c5ffcf61",
}
DATA = EXT / "cgvqm"
CGVQD = DATA / "cgvqd"
PATTERNS = ("xess_input_scale", "nppd_spp", "alsarr_shading_budget")


def extract(paths):
    exe = EXT / "reshade" / "tools" / "7za.exe"
    args = [exe, "x", DATA / "cgvqd.zip.001", f"-o{DATA}", "-y", "-bso0", "-bsp0"]
    subprocess.run([str(p) for p in [*args, *paths]], check=True)


def material():
    for name, digest in DIGESTS.items():
        download(RELEASE + name, DATA / name, digest)
    if not (CGVQD / "dmos.csv").is_file() or not (CGVQD / "License.pdf").is_file():
        extract((r"cgvqddmos.csv", r"cgvqdLicense.pdf"))
    with (CGVQD / "dmos.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = [row for row in csv.DictReader(f) if row["distortion_type"] in PATTERNS and row["distortion_level"] != "Ref"]
    selection = []
    for scenario in PATTERNS:
        group = [row for row in rows if row["distortion_type"] == scenario]
        for scene in sorted({row["scene_name"] for row in group}):
            scene_rows = sorted((row for row in group if row["scene_name"] == scene),
                                key=lambda r: float(re.search(r"\d+(?:\.\d+)?", r["distortion_label"])[0]))
            if scenario == "xess_input_scale":
                selection.extend(scene_rows)
            else:
                selection.extend([scene_rows[0], scene_rows[len(scene_rows) // 2]])
    filenames = sorted({r[key] for r in selection for key in ("dist_vid_path", "ref_vid_path")})
    if any(Path(f).name != f or not f.endswith(".mp4") for f in filenames):
        raise ValueError("Unexpected clip path in metadata")
    pending = [f"cgvqd/vids/{f}" for f in filenames if not (CGVQD / "vids" / f).is_file()]
    if pending:
        extract(pending)
    missing = [f for f in filenames if not (CGVQD / "vids" / f).is_file()]
    if missing:
        raise FileNotFoundError(f"Archive extraction did not produce {missing[0]}")
    return selection


def clip_metadata(path):
    video = cv2.VideoCapture(str(path))
    if not video.isOpened():
        raise ValueError(f"Cannot decode {path.name}")
    meta = tuple(int(video.get(prop)) for prop in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FRAME_COUNT))
    meta += (video.get(cv2.CAP_PROP_FPS),)
    video.release()
    return meta


def frames(path, wanted, size):
    video = cv2.VideoCapture(str(path))
    result = []
    last = max(wanted)
    for index in range(last + 1):
        ok, frame = video.read()
        if not ok:
            break
        if index in wanted:
            h, w = frame.shape[:2]
            x, y = (w - size) // 2, (h - size) // 2
            result.append(cv2.cvtColor(frame[y:y + size, x:x + size], cv2.COLOR_BGR2RGB))
    video.release()
    if len(result) != len(wanted):
        raise ValueError(f"Decoded {len(result)} requested frames from {path.name}, expected {len(wanted)}")
    return torch.from_numpy(np.stack(result)).permute(0, 3, 1, 2).to(DEV, dtype=torch.float32) / 255


@torch.inference_mode()
def assess(rows, roles, output, size):
    specs = [("Acuity HQ", settings(roles["candidate"]["Acuity HQ"])),
             ("Acuity Fast", settings(roles["candidate"]["Acuity Fast"]))]
    specs += [("Acuity Lite", Setting("Acuity Lite", (0.8, 0.73, 0.0, 0.0), True))]
    specs += [(method, settings(values["global"])) for method, values in roles["native"].items()]
    metrics = ImageMetrics(DEV)
    results = {}
    if output.exists():
        results = json.loads(output.read_text(encoding="utf-8"))
    for row in rows:
        name = row["dist_vid_path"]
        if name in results:
            continue
        a, b = (CGVQD / "vids" / row[key] for key in ("dist_vid_path", "ref_vid_path"))
        actual, reference = clip_metadata(a), clip_metadata(b)
        if actual != reference or min(actual[:2]) < size:
            results[name] = {"error": "Mismatched metadata or undersized source", "dist": actual, "ref": reference}
        else:
            picks = sorted({int(actual[2] * f) for f in (0.14, 0.33, 0.61, 0.84)})
            source, truth = frames(a, picks, size), frames(b, picks, size)
            compared = {"Input": source}
            for method, spec in specs:
                compared[method] = q8(batch(spec, source))
            scores = {method: metrics.score(image, truth) for method, image in compared.items()}
            results[name] = {"scene": row["scene_name"], "category": row["distortion_type"],
                             "level": row["distortion_level"], "metadata": actual, "frames": picks,
                             "crop": size, "scores": scores}
            print(row["scene_name"], row["distortion_type"], row["distortion_level"],
                  f"LPIPS {np.mean(scores['Input']['lpips']):.4f} -> {np.mean(scores['Acuity HQ']['lpips']):.4f}", flush=True)
        write_json(output, results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roles", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--crop", type=int, default=384)
    args = parser.parse_args()
    assess(material(), json.loads(args.roles.read_text(encoding="utf-8")), args.output, args.crop)
