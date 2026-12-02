"""Interleaved timing of the compute (ACUITY_COMPUTE=1) and temporal (ACUITY_TEMPORAL=1) paths, HQ and Fast,
P11 baseline vs the production shader, default and fixed strength. -> research/claude_timing_cs_p15.json"""
import time_claude as t
from pathlib import Path
S = t.SHADER
P11 = Path("baselines/AcuityP11.fx").resolve()
def entries():
    e = {}
    for name, sh in (("P15", S), ("P11", P11)):
        for tier, f in (("HQ", 0), ("Fast", 1)):
            for path, comp, temp in (("compute", True, False), ("temporal", False, True)):
                for mode, a in (("default", 1), ("fixed", 0)):
                    e[f"{name} {tier} {path} {mode}"] = (sh, f, comp, temp, a)
    return e
t.acuity_entries = entries
t.main(repeat=9, out=Path("research/claude_timing_cs_p15.json"))
