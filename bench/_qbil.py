"""Find the hardware bilinear weight quantization: compare GPU vs mirror m-map variants."""
import torch, candidate_ref as cr
from candidate_gpu import draw_sequence, calibration_inputs
from candidate_ref import Controls, spatial
img = calibration_inputs(200, 150)[1]
gpu = draw_sequence(img, [(Controls(debug=0), 1, 16.7)], False, 1)
for mode in ("exact", "floor256", "round256"):
    cr.BILINEAR_QUANT = mode
    ref = spatial(img, Controls(), False, 1)
    print(mode, (gpu - ref).abs().max().item())
