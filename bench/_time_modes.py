"""Focused interleaved timing of Acuity modes 0/1/2 (HQ, Lite) with the competitors. -> research/claude_timing_p7_modes.json"""
import time_claude as t
from pathlib import Path
S = t.SHADER
t.acuity_entries = lambda: {f"Acuity {n} {m}": (S, f, False, False, a) for n, f in (("HQ", 0), ("Fast", 1), ("Lite", 2))
                            for m, a in (("fixed", 0), ("noise floor", 1), ("regional", 2))}
t.main(repeat=9, out=Path("research/claude_timing_p7_modes.json"))
