import json, sys, numpy as np
from select_settings import summary_score
d = json.load(open(sys.argv[1]))['results']; ref = d['Input']
fams = ['sharp', 'blur', 'upscale', 'noise', 'alias']
def fm(r, f, m): return np.mean([np.mean(r[k][m]) for k in r if k.startswith(f + '/')])
out = {}
print(f"{'method':34s} comp  " + " ".join(f"{f[:5]:>5s}:dR/ldR/tx" for f in fams[1:]))
for name, r in d.items():
    s = summary_score(r, ref)
    row = {"composite": float(s)}
    for f in fams:
        row[f] = {m: float(fm(r, f, m)) for m in ('lpips', 'detail_rmse', 'low_detail_rmse', 'texture_db', 'gradient_rmse')}
    out[name] = row
    print(f"{name[:34]:34s} {s:.3f} " + " ".join(f"{row[f]['detail_rmse']:5.1f}/{row[f]['low_detail_rmse']:4.1f}/{row[f]['texture_db']:+.2f}" for f in fams[1:]), f"sh dR {row['sharp']['detail_rmse']:.2f}")
# mild cases
for case in ('blur/mild', 'blur/taa', 'upscale/lanczos75'):
    print(case, " ".join(f"{n.split(' 0.')[0][:16]}={np.mean(d[n][case]['lpips']):.4f}" for n in d if n.startswith(('Acuity HQ', 'Input', 'AMD', 'RCAS'))))
json.dump(out, open(sys.argv[2], 'w'), indent=1)
