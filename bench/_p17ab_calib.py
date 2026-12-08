"""AB1 calibration (pre-registered): 25th / 75th percentile of the local blur estimate on dev edges (|grad|^2 above its
75th percentile, i.e. edge pixels). -> research/claude_p17ab_calib.json"""
import json
import numpy as np, torch
import p17_sets as ps
import ng_proto as ng
from _p9_pareto import data

with torch.inference_mode():
    vals = []
    for grp, x, r in data("dev"):
        y = ng.ylum(x)
        s, e = ps.blur_sigma(y)
        m = e > torch.quantile(e.flatten()[::97].float(), 0.75)
        vals.append(s[m].flatten().cpu().numpy())
    v = np.concatenate(vals); q = np.percentile(v, [5, 25, 50, 75, 95])
    print("percentiles 5/25/50/75/95:", np.round(q, 3))
    json.dump({"ramp": [float(q[1]), float(q[3])], "percentiles_5_25_50_75_95": [float(t) for t in q]}, open("research/claude_p17ab_calib.json", "w"), indent=1)
