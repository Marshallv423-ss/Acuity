import torch, candidate_ref as cr
from candidate_ref import Controls, spatial
from restoration_probes import noise_probes, signal_std
from common import q8
from methods import luma
import p9_proto as pp
cr.ADAPTIVE = 1
noise = noise_probes()
C = {"P8 s0.8": lambda x: spatial(x, Controls(), False), "P8 s2.4": lambda x: spatial(x, Controls(strength=2.4), False)}
for nfm in (1, 1.5, 2, 3):
    for g in (False, True): C[f"P9 nfm{nfm} grain{int(g)}"] = (lambda nfm, g: lambda x: pp.p9(x, 0.8, nfm=nfm, grain=g))(nfm, g)
with torch.no_grad():
    for k, fn in C.items():
        r = [round(signal_std(q8(fn(n[None]))[0], luma) / signal_std(n, luma), 3) for kk, l, s, n in noise if kk == "luma"]
        print(f"{k:22s} {r}")
