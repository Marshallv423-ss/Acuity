import candidate_ref as cr
from candidate_ref import Controls, spatial
from exp_spatial import score, fmt
for fast, name in ((False, "HQ"), (True, "Fast"), (2, "Lite")):
    for ad in (False, True):
        cr.ADAPTIVE = ad
        print(fmt(f"{name} adaptive={int(ad)}", score(lambda x: spatial(x, Controls(), fast), "val", 40)), flush=True)
