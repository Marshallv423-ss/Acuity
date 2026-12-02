"""Interleaved timing of P12 modes 0/1/2 (HQ, Fast, Lite) and the P11 baseline (all tiers, default). -> research/claude_timing_p12_modes.json"""
import time_claude as t
from pathlib import Path
S = t.SHADER
P11 = Path("baselines/AcuityP11.fx").resolve()
def entries():
    e = {f"Acuity {n} {m}": (S, f, False, False, a) for n, f in (("HQ", 0), ("Fast", 1), ("Lite", 2))
         for m, a in (("fixed", 0), ("noise floor", 1), ("regional", 2))}
    e.update({f"P11 {n} default": (P11, f, False, False, 1) for n, f in (("HQ", 0), ("Fast", 1), ("Lite", 2))})
    return e
t.acuity_entries = entries
t.main(repeat=9, out=Path("research/claude_timing_p12_modes.json"))
