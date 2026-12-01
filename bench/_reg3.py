import sys, torch
from global_strength import make_grid
from eval_global import run
c = {"grid8 dense": make_grid(4, .45, .5, 2.5, 8, False), "grid8 rook": make_grid(4, .45, .5, 2.5, 8, "rook"),
     "grid16 rook": make_grid(4, .45, .5, 2.5, 16, "rook")}
run(sys.argv[1], 40, c)
