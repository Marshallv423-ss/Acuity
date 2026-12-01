"""Cost ablation of the mode-1 noise floor: which part costs the +0.04 ms at 4K? -> research/claude_cost_noisefloor.json"""
from pathlib import Path
import time_claude as t
S = Path(t.SHADER); src = S.read_text(encoding="utf-8")
def variant(name, *subs):
    s = src
    for a, b in subs:
        assert s.count(a) == 1, a; s = s.replace(a, b)
    p = Path("_cost") / f"{name}.fx"; p.write_text(s, encoding="utf-8"); return p
LOOK = "float noise = _ACUITY_NOISE_GAIN * tex2Dlod(AcuityScaleLinear, uvl).x;"
BLK = """    float2 stats = ((AcuitySite(origin + int2(1, 0)) + AcuitySite(origin + int2(5, 3))) +
                    (AcuitySite(origin + int2(2, 4)) + AcuitySite(origin + int2(6, 7)))).zw;
    return stats.y > 0.0 ? stats.x / (2.0 * stats.y) : 1e6;"""
nolook = variant("nolook", (LOOK, "float noise = _ACUITY_NOISE_GAIN * 0.003;"))
trivial = variant("trivial", (LOOK, "float noise = _ACUITY_NOISE_GAIN * 0.003;"), (BLK, "    return 0.003;"))
t.acuity_entries = lambda: {f"{n} {lab}": (sh, f, False, False, a) for n, f in (("HQ", 0), ("Lite", 2))
    for lab, sh, a in (("fixed", S, 0), ("mode1", S, 1), ("mode1 no lookup", nolook, 1), ("mode1 empty passes", trivial, 1))}
t.main(repeat=9, out=Path("research/claude_cost_noisefloor.json"))
