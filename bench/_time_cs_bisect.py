"""Bisect the compute/temporal-path regression: P11, P12 (saturate removal + debug branch), P15 (debug views 3-5)."""
import time_claude as t
from pathlib import Path
V = {"P11": Path("baselines/AcuityP11.fx").resolve(), "P12": Path("baselines/AcuityP12.fx").resolve(), "P15": t.SHADER}
def entries():
    return {f"{n} HQ {p} default": (sh, 0, c, tp, 1) for n, sh in V.items() for p, c, tp in (("compute", True, False), ("temporal", False, True))}
t.acuity_entries = entries
t.main(repeat=11, out=Path("research/claude_timing_cs_bisect.json"))
