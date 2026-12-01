"""Lite on val and all tiers on indep: compress/saturate (shipping) vs clamp. -> research/claude_gamut2_{split}.json"""
import sys
import candidate_ref as cr
from candidate_ref import Controls, spatial
def tier(fast, gamut, controls=Controls()):
    def fn(x):
        old = cr.GAMUT; cr.GAMUT = gamut
        try: return spatial(x, controls, fast)
        finally: cr.GAMUT = old
    return fn
from eval_global import run
which = sys.argv[1]
tiers = (("Lite", 2),) if which == "val" else (("HQ", False), ("Fast", True), ("Lite", 2))
cands = {"input": lambda x: x}
for name, fast in tiers:
    for g in ("compress", "clamp"):
        cands[f"{name} {g}"] = tier(fast, g)
run(which, 40, cands, out=f"research/claude_gamut2_{which}.json")
