import sys
from candidate_ref import Controls, spatial
from global_strength import make_tier, make_map
from eval_global import run
c = {"HQ frame": make_map(4, .45, .5, 2.5, None)}
for w in (8, 4, 2):
    c[f"HQ grid{w}"] = make_tier(False, 4, .45, .5, 2.5, width=w)
run(sys.argv[1], 40, c)
