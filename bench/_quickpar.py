import torch
from candidate_gpu import draw_sequence, calibration_inputs
from candidate_ref import Controls, spatial, regional_multiplier
for (w, h) in ((131, 97), (200, 150), (1, 17)):
    img = calibration_inputs(w, h)[1 if w > 1 else 0]
    for fast in (False, True, 2):
        a = draw_sequence(img, [(Controls(), 1, 16.7)], fast, 1)
        r = spatial(img, Controls(), fast, 1)
        print(w, h, fast, "max", (a - r).abs().max().item(), "m range", regional_multiplier(img[:, :3]).min().item(), regional_multiplier(img[:, :3]).max().item())
