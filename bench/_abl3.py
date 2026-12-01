import torch, sys, json
from exp_p4 import model, famscore, probes
V = ("sharp/native", "blur/mild", "blur/moderate", "blur/severe", "blur/taa", "blur/mixed", "upscale/bilinear50", "upscale/lanczos75", "upscale/bicubic83", "noise/grain", "alias/subpixel")
cands = {"ship": {}, "hi3": {"hi": 3.0}, "hi4": {"hi": 4.0}, "s6 hi4": {"slope": 6.0, "hi": 4.0},
         "hi4 lo.7": {"hi": 4.0, "lo": 0.7}, "hi4 piv.42": {"hi": 4.0, "pivot": 0.42}}
cands = {k: cands[k] for k in sys.argv[1:] if k in cands} if len(sys.argv) > 1 and not sys.argv[1].startswith("[") else ({json.dumps(o): o for o in json.loads(sys.argv[1])} if len(sys.argv) > 1 else cands)
for name, o in cands.items():
    fn = model(o)
    f, res = famscore(fn, "val", 20)
    print(f"{name[:30]:30s}", " ".join(f"{v.split('/')[1][:6]} {sum(res[v]['lpips'])/len(res[v]['lpips']):.4f}/{sum(res[v]['detail_rmse'])/len(res[v]['detail_rmse']):.1f}" for v in V), flush=True)
