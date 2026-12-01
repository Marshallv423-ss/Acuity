"""H8: does HQ's soft-peak allowance (or its far/diag taps) cause the alias-family LPIPS gap? Ablations on val, per variant.
-> research/claude_h8_val.json"""
import candidate_ref as cr
from candidate_ref import Controls, spatial
from eval_global import run
base = cr.FITS[False]
def variant(**kw):
    names = ("k1", "k2", "k3", "freq", "base", "ratio_min", "transition", "margin", "peaks", "grain")
    fit = tuple(kw.get(n, v) for n, v in zip(names, base))
    def fn(x):
        cr.FITS[False] = fit
        try: return spatial(x, Controls(), False)
        finally: cr.FITS[False] = base
    return fn
cands = {"input": lambda x: x, "HQ": variant(), "HQ peaks0": variant(peaks=0.0), "HQ peaks0.5": variant(peaks=0.55),
         "Lite": lambda x: spatial(x, Controls(), 2)}
run("val", 40, cands, out="research/claude_h8_val.json")
