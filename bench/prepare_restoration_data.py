"""Fetch the evaluation sources with content hashes and extract only the selected split."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil
import tarfile
import tempfile
from urllib.request import urlopen

EXT = Path(__file__).resolve().parent / "ext"
BSDS_SOURCE = "https://www2.eecs.berkeley.edu/Research/Projects/CS/vision/grouping/BSR/BSR_bsds500.tgz"
BSDS_SHA256 = "97e49d31764f3912f0c4122707d53062ac9e783ba0f095e447a4d53c1a41af8e"
BSDS_IMAGES = EXT / "bsds500" / "BSR" / "BSDS500" / "data" / "images"
COUNTS = {"train": 200, "val": 100, "test": 200}
DOCK_SOURCE = "https://raw.githubusercontent.com/IntelLabs/cgvqm/c4f1222c978e2c853609cf38d240920cfb92d15e/media/"
DOCK_SHA256 = {
    "Dock_ref.mp4": "b975905ba0fa94311ab4b2790c5f634d9286ec0ec9873eba6eebfe010a8e78e4",
    "Dock_dist.mp4": "7c82d57dd7c17ad9777c78930695cb28afa587369e05f7f8a0128f5b14fbd006",
}


def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def download(url, path, checksum):
    if path.is_file() and sha256(path) == checksum:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
        staged = Path(scratch) / "download"
        with urlopen(url, timeout=60) as data, staged.open("wb") as f:
            shutil.copyfileobj(data, f)
        if sha256(staged) != checksum:
            raise ValueError(f"SHA-256 mismatch for {url}")
        staged.replace(path)


def prepare_bsds(splits):
    archive = EXT / "bsds500" / "BSR_bsds500.tgz"
    download(BSDS_SOURCE, archive, BSDS_SHA256)
    for split in splits:
        (BSDS_IMAGES / split).mkdir(parents=True, exist_ok=True)
    pattern = re.compile(r"BSR/BSDS500/data/images/(train|val|test)/(\d+\.jpg)")
    with tarfile.open(archive, "r:gz") as f:
        for entry in f:
            match = pattern.fullmatch(entry.name)
            if entry.isfile() and match and match[1] in splits:
                with f.extractfile(entry) as src, (BSDS_IMAGES / match[1] / match[2]).open("wb") as dest:
                    shutil.copyfileobj(src, dest)
    for split in splits:
        count = len(list((BSDS_IMAGES / split).glob("*.jpg")))
        if count != COUNTS[split]:
            raise ValueError(f"{split} contains {count} images, expected {COUNTS[split]}")


def prepare_dock():
    for name, checksum in DOCK_SHA256.items():
        download(DOCK_SOURCE + name, EXT / "cgvqm" / name, checksum)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", nargs="+", choices=COUNTS, default=["train", "val"])
    parser.add_argument("--dock", action="store_true", help="Also fetch the Intel Dock pair")
    args = parser.parse_args()
    prepare_bsds(args.split)
    if args.dock:
        prepare_dock()
