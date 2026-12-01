from global_strength import make_tier
from exp_spatial import score, fmt
for k in (3, 4, 5):
    for r0 in (.42, .45, .48):
        print(fmt(f"k{k} r0{r0}", score(make_tier(False, k, r0, .5, 2.5, width=4), "train")), flush=True)
for lo, hi in ((.4, 2.5), (.6, 2.5), (.5, 2.0), (.5, 3.0)):
    print(fmt(f"k4 r0.45 lo{lo} hi{hi}", score(make_tier(False, 4, .45, lo, hi, width=4), "train")), flush=True)
