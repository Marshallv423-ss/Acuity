import sys, json
from exp_p4 import model, famscore
P5 = {"rsmooth": 1, "rmed": True, "valid": 1e-4, "noise": [1, "min"]}
V = ('sharp/native', 'blur/mild', 'blur/taa', 'upscale/lanczos75', 'upscale/bicubic83', 'blur/moderate', 'blur/severe', 'upscale/bilinear50', 'noise/grain', 'alias/subpixel')
cands = {"P5": P5, "med5": {**P5, "rsmooth": 2}, "med7": {**P5, "rsmooth": 3}, "med9": {**P5, "rsmooth": 4}, "flatten": {**P5, "flatten": True}}
for n in (sys.argv[1:] or cands):
    fam, res = famscore(model(cands[n]), "val", 20)
    print(f"{n:8s} " + " ".join(f"{v.split('/')[1][:7]}={sum(res[v]['lpips'])/len(res[v]['lpips']):.4f}" for v in V) + "  fam " + " ".join(f"{f[:4]}={fam[f]['lpips']:.4f}/{fam[f]['detail_rmse']:.2f}" for f in fam), flush=True)
