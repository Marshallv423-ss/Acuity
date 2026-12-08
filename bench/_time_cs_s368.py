"""SweetOpt P16 region 368 (bit-exact mad form of the regional texel coordinate): compute/temporal timing vs P16."""
import time_claude as t
from pathlib import Path
V = {"P16": t.SHADER, "S368": Path("experimental/AcuityS368.fx").resolve()}
def entries():
    return {f"{n} {q} {p} default": (sh, f, c, tp, 1) for n, sh in V.items() for q, f in (("HQ", 0), ("Fast", 1))
            for p, c, tp in (("compute", True, False), ("temporal", False, True))}
t.acuity_entries = entries
t.main(repeat=11, out=Path("research/claude_timing_cs_s368.json"))
