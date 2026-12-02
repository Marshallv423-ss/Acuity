"""W15: does the input's high/mid spectral energy ratio separate soft-reading families where the pixel-scale term helps
(BSDS blur/upscale) from those where it hurts (Gaussian splats)? Prints per family the ratio
R = power(0.35-0.5 c/px) / power(0.1-0.3 c/px) of input luma, and the regional softness m the shader reads.
usage: python _w15_cue.py"""
import torch, numpy as np
import _p9_pareto as pp
import candidate_ref as cr
from methods import luma
torch.set_grad_enabled(False)
rows = {}
for split in ("splat_dev", "dev", "bsds_val", "fh6_dev"):
    for grp, x, ref in pp.data(split):
        lx = luma(x)[:, 0]
        R = (pp.spec_power(lx, 0.35, 0.50) / pp.spec_power(lx, 0.10, 0.30))
        lr = luma(ref)[:, 0]; Rr = (pp.spec_power(lr, 0.35, 0.50) / pp.spec_power(lr, 0.10, 0.30))
        m, _ = cr.regional(x, 1)
        key = f"{split}:{grp.split('/')[0] if split == 'splat_dev' else grp}"
        for i in range(x.shape[0]):
            rows.setdefault(key, []).append((float(R[i]), float(Rr[i]), float(m[i].mean()), float((m[i] > 0.5).float().mean())))
for k, v in rows.items():
    a = np.array(v)
    print(f"{k:40s} n {len(v):3d}  R_in {np.median(a[:,0]):.4f} [{a[:,0].min():.4f}, {a[:,0].max():.4f}]  R_ref {np.median(a[:,1]):.4f}  m {a[:,2].mean():.3f}  frac soft {a[:,3].mean():.2f}")
