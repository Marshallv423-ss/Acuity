"""Cache every set's (input, reference) tiles to bench/ext/v2_cache/<set>.pt (fp16, CPU) for NN1 training and scoring.
usage: python _nn1_cache.py [sets...]"""
import sys
from pathlib import Path
import torch
from _p9_pareto import data

SETS = ("qrisp_test", "qrisp_train", "fh6_dev", "dev", "bsds_val", "gameir_train",
        "qrisp_train2", "arm_nss", "val", "splat_dev", "srgd_test", "gameir_test")
OUT = Path(__file__).parent / "ext" / "v2_cache"

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for s in sys.argv[1:] or SETS:
        p = OUT / f"{s}.pt"
        if p.exists(): print("cached", s); continue
        items = [(g, x.half().cpu(), r.half().cpu()) for g, x, r in data(s)]
        torch.save(items, p); print(s, len(items), "groups", sum(x.shape[0] for _, x, _ in items), "tiles", flush=True)
