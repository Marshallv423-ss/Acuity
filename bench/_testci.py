import json, numpy as np
d = json.load(open('research/claude_test_p5_spatial.json'))['results']
rng = np.random.default_rng(0)
def fam(r, f, m): return np.mean([np.asarray(r[k][m]) for k in r if k.startswith(f + '/')], 0)
pairs = [('Acuity HQ 0.8/0.73/0.0/0.0', 'Acuity HQ fixed 0.8/0.73/0.0/0.0'), ('Acuity Lite 0.8/0.73/0.0/0.0', 'Acuity Lite fixed 0.8/0.73/0.0/0.0'),
         ('Acuity HQ 0.8/0.73/0.0/0.0', 'LumaSharpen 0.65/0.035/1/1.0'), ('Acuity Lite 0.8/0.73/0.0/0.0', 'RCAS 1.0/True')]
for a, b in pairs:
    print(a[:12], 'vs', b[:22])
    for f in ('sharp', 'blur', 'upscale', 'noise', 'alias'):
        for m in ('lpips', 'detail_rmse', 'low_detail_rmse'):
            x = fam(d[a], f, m) - fam(d[b], f, m)
            bs = [x[rng.integers(0, len(x), len(x))].mean() for _ in range(2000)]
            lo, hi = np.percentile(bs, [2.5, 97.5])
            print(f"  {f:7s} {m:15s} {x.mean():+.4f} [{lo:+.4f},{hi:+.4f}]")
