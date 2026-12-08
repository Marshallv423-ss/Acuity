"""W19: time bit-exact compute-path variants (saturate restored in the tile load; uniform-branch debug value) vs P11/P15."""
import time_claude as t
from pathlib import Path
V = {"P11": Path("baselines/AcuityP11.fx").resolve(), "P15": t.SHADER,
     "CSa": Path("experimental/AcuityCSa.fx").resolve(), "CSb": Path("experimental/AcuityCSb.fx").resolve(),
     "CSab": Path("experimental/AcuityCSab.fx").resolve()}
def entries():
    return {f"{n} {q} {p} default": (sh, f, c, tp, 1) for n, sh in V.items() for q, f in (("HQ", 0), ("Fast", 1))
            for p, c, tp in (("compute", True, False), ("temporal", False, True))}
t.acuity_entries = entries
t.main(repeat=11, out=Path("research/claude_timing_cs_w19.json"))
