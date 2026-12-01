import sys
from candidate_ref import Controls, spatial
from global_strength import make_tier, make_grid
from eval_global import run
c = {"HQ": lambda x: spatial(x, Controls(), False), "HQ grid": make_tier(False, 4, .45, .5, 2.5),
     "Fast": lambda x: spatial(x, Controls(), True), "Fast grid": make_tier(True, 4, .45, .5, 2.5),
     "Lite": lambda x: spatial(x, Controls(), 2), "Lite grid": make_tier(2, 4, .45, .5, 2.5)}
run(sys.argv[1], 40, c)
