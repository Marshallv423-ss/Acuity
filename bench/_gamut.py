"""SDR gamut handling: chroma compression (shipping) vs luma-shift clamping, mode 1, all tiers. -> research/claude_gamut_{split}.json"""
import sys
import candidate_ref as cr
from candidate_ref import Controls, spatial
from eval_global import run
def tier(fast, gamut, controls=Controls()):
    def fn(x):
        old = cr.GAMUT; cr.GAMUT = gamut
        try: return spatial(x, controls, fast)
        finally: cr.GAMUT = old
    return fn
which = sys.argv[1]
cands = {"input": lambda x: x}
for name, fast in (("HQ", False), ("Fast", True), ("Lite", 2)):
    for g in ("compress", "clamp"):
        cands[f"{name} {g}"] = tier(fast, g)
cands["HQ heavy compress"] = tier(False, "compress", Controls(preset=2))
cands["HQ heavy clamp"] = tier(False, "clamp", Controls(preset=2))
run(which, int(sys.argv[2]) if len(sys.argv) > 2 else 40, cands, out=f"research/claude_gamut_{which}.json")
