"""Interleaved timing of P10 modes 0/1/2 (HQ, Fast, Lite), the P8 baseline (HQ/Fast default) and competitors. -> research/claude_timing_p10_modes.json"""
import time_claude as t
from pathlib import Path
S = t.SHADER
P8 = Path("baselines/AcuityP8.fx").resolve(); P9 = Path("baselines/AcuityP9.fx").resolve()
def entries():
    e = {f"Acuity {n} {m}": (S, f, False, False, a) for n, f in (("HQ", 0), ("Fast", 1), ("Lite", 2))
         for m, a in (("fixed", 0), ("noise floor", 1), ("regional", 2))}
    e.update({f"P8 {n} default": (P8, f, False, False, 1) for n, f in (("HQ", 0), ("Fast", 1))})
    e.update({f"P9 {n} default": (P9, f, False, False, 1) for n, f in (("HQ", 0), ("Fast", 1))})
    return e
t.acuity_entries = entries
t.main(repeat=9, out=Path("research/claude_timing_p10_modes.json"))
