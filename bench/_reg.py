import torch
from candidate_ref import Controls, spatial
from global_strength import make_map, make
from eval_global import run
x = torch.rand(2, 3, 64, 64, device="cuda")
a = make(4, .45, .5, 2.5)(x); b = make_map(4, .45, .5, 2.5, None)(x)
print("parity", (a - b).abs().max().item())
c = {"HQ": lambda x: spatial(x, Controls(), False), "A frame": make_map(4, .45, .5, 2.5, None)}
for s in (8, 16, 32, 64):
    c[f"A sigma{s}"] = make_map(4, .45, .5, 2.5, s)
import sys
run(sys.argv[1], 40, c)
