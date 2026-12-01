import torch, candidate_gpu as cg
from pathlib import Path
from candidate_ref import Controls, spatial
from candidate_gpu import calibration_inputs
src = Path("../Acuity.fx").read_text(encoding="utf-8")
cur = src[src.index("float AcuityScale(int2 pix)"):]
cur = cur[:cur.index("\n}\n") + 3]
old = Path("_variants/scaleorig.hlsl").read_text(encoding="utf-8")
v = src.replace(cur, old).replace("sampler AcuityCellsLinear {", "sampler AcuityCells { Texture = AcuityCellTex; MinFilter = POINT; MagFilter = POINT; MipFilter = POINT; AddressU = CLAMP; AddressV = CLAMP; };\nsampler AcuityCellsLinear {")
p = Path(__import__("os").environ["TEMP"]) / "diag" ; p.mkdir(exist_ok=True); f = p / "Acuity.fx"; f.write_text(v, encoding="utf-8")
cg.CANDIDATE = f
img = calibration_inputs(200, 150)[1]
a = cg.draw_sequence(img, [(Controls(), 1, 16.7)], False, 1)
print("gather + exact lookup:", (a - spatial(img, Controls(), False, 1)).abs().max().item())
