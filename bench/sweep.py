from optimize import *
from acuity import acuity
P0 = dict(A=3.3832, B=1.0792, Fr=-0.3084, qc=0.9016, q0=0.2175, ov_rel=0.0149)
for S in (0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0):
    for ov in ((0.015, 0.05, 0.12, 0.25) if S >= 1.0 else (0.015,)):
        p = dict(P0, A=P0['A']*S, B=P0['B']*S, Fr=P0['Fr']*S, ov_rel=ov)
        report(f"S={S} ov={ov}", lambda x: acuity(x, p))
