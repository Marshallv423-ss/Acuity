import candidate_ref as cr
from candidate_ref import Controls, spatial
from exp_spatial import edge_stats
for preset in (0, 2, 4):
    for ad in (False, True):
        cr.ADAPTIVE = ad
        r = edge_stats(lambda x: spatial(x, Controls(preset=preset), False))
        print(f"preset {preset} adaptive {int(ad)}: " + " ".join(f"{k} {v:.3f}" for k, v in r.items()))
