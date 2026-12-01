import torch
from benchmark_spatial import datasets
from exp_p4 import noise_floor
ids, truth, inputs = datasets("train", 24)
for mode in ("min", "-2"):
    print("mode", mode)
    for fam, name, x in inputs:
        nf = noise_floor(x.cuda()[:, :3], 1, mode)
        print(f"  {fam}/{name:12s} median {nf.median().item()*255:.2f} p90 {nf.flatten().quantile(.9).item()*255:.2f} (8-bit units)")
