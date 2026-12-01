import sys, torch
from candidate_ref import Controls, spatial
from global_strength import make_map, make_grid
from eval_global import run
c = {"HQ": lambda x: spatial(x, Controls(), False), "A frame": make_map(4, .45, .5, 2.5, None),
     "grid16 dense": make_grid(4, .45, .5, 2.5, 16, False), "grid16 sparse": make_grid(4, .45, .5, 2.5, 16, True),
     "grid8 sparse": make_grid(4, .45, .5, 2.5, 8, True)}
run(sys.argv[1], 40, c)
