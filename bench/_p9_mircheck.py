import torch, candidate_ref as cr, p9_proto as pp
from candidate_ref import Controls, spatial
import p9_data
cr.ADAPTIVE = 1
for key, d, r in list(p9_data.load("dev", 2))[:4]:
    with torch.no_grad():
        a = spatial(d, Controls(), False)
        cr.BAND = None; b = pp.p9(d, 0.8, 4.0, nfm=3, rho=1.0); cr.BAND = (4.0, 3.0, 0.2)
    print(key, (a - b).abs().max().item(), (a[:, :3] - d[:, :3]).abs().mean().item(), flush=True)
