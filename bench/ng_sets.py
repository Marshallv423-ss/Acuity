"""Candidate sets for _ng_eval.py (NG research, 2026-12-02)."""
import json
import numpy as np
import ng_proto as ng
from _p9_pareto import usm, native

S_GRID = (0.2, 0.4, 0.8, 1.2, 1.6, 2.4, 3.2)


def baselines(c, lite=False):
    c["Input"] = lambda x: x
    for S in S_GRID:
        c[f"P15 HQ S{S}"] = ng.p15(S)
        if lite: c[f"P15 Lite S{S}"] = ng.p15(S, 2)
    for a in (0.25, 0.5, 0.75, 1.0): c[f"USM1.0 a{a}"] = usm(1.0, a)
    return c


def kernel_hp(K):
    return lambda y: ng.conv(y, K)


def set_a1():
    """H26: band-pass kernels (fitted to the dev real-render target, DoG) in P15's band slot."""
    c = baselines({})
    ks = json.load(open("research/claude_ng_kernels.json"))
    for name in ("fit energy 5x5", "fit energy 7x7", "fit reliable 5x5", "DoG 0.6/1.2 f0.0", "DoG 0.7/1.4 f0.0"):
        K = np.array(ks[name]["kernel"])
        tag = name.replace("fit ", "").replace(" f0.0", "").replace(" ", "")
        for S in S_GRID:
            c[f"A1 {tag} S{S}"] = ng.in_p15(kernel_hp(K), S)
    return c


def set_comp():
    """Competitors at a few strengths (for the final comparison tables)."""
    c = {}
    for s in (0.25, 0.5, 1.0): c[f"AMD CAS {s}"] = native("AMD CAS", (s,))
    for s in (1.0, 0.5, 0.0): c[f"RCAS {s}"] = native("RCAS", (s, False))
    for s in (0.25, 0.5, 1.0): c[f"NIS {s}"] = native("NIS", (s,))
    for s in (0.35, 0.65, 1.25): c[f"LumaSharpen {s}"] = native("LumaSharpen", (s, 0.035, 1, 1.0))
    for s in (0.5, 1.0, 2.0): c[f"AdaptiveSharpen {s}"] = native("AdaptiveSharpen", (s,))
    return c


SETS = {"a1": set_a1, "comp": set_comp}


def set_b1():
    """H27: directional band (P15's 1-D band profile along the structure-tensor normal, blended with P15's isotropic
    band by coherence) in P15's band slot. P15 itself is the matched isotropic control (same profile, same machinery)."""
    c = baselines({})
    for tag, kw in (("n", dict()), ("nt25", dict(tangent=0.25)), ("n p2", dict(power=2.0)), ("nt25 r2", dict(tangent=0.25, rho=2.0))):
        hp = ng.directional(**kw)
        for S in S_GRID:
            c[f"B1 {tag} S{S}"] = ng.in_p15(hp, S)
    return c


SETS["b1"] = set_b1


def set_b2():
    """H27 ablations: coherence power, tensor scale, pure 1-D everywhere, band-pass (DoG 0.6/1.2-like) normal profile."""
    c = baselines({})
    for tag, kw in (("n p0.5", dict(power=0.5)), ("n p0", dict(power=0.0)), ("n r0.7", dict(rho=0.7)), ("n r1.5", dict(rho=1.5)),
                    ("n q0.3", dict(q=0.3))):
        hp = ng.directional(**kw)
        for S in S_GRID:
            c[f"B2 {tag} S{S}"] = ng.in_p15(hp, S)
    return c


SETS["b2"] = set_b2


def set_e2():
    """NG-E2: LPIPS-trained D4 7x7 band kernel (research/claude_ng_e2_kernel.json) in P15's band slot."""
    c = baselines({})
    K = np.array(json.load(open("research/claude_ng_e2_kernel.json"))["kernel"])
    for S in S_GRID:
        c[f"E2 S{S}"] = ng.in_p15(kernel_hp(K), S)
    return c


SETS["e2"] = set_e2


def set_e3():
    """NG-E2 variants: 5x5 (same taps as P15's band), target g 1.3, second seed."""
    c = baselines({})
    for tag in ("e2r2", "e2g13", "e2s1"):
        K = np.array(json.load(open(f"research/claude_ng_{tag}_kernel.json"))["kernel"])
        for S in S_GRID:
            c[f"E3 {tag} S{S}"] = ng.in_p15(kernel_hp(K), S)
    return c


SETS["e3"] = set_e3


NG1 = None


def ng1_hp():
    K = np.array(json.load(open("research/claude_ng_candidate_ng1.json"))["kernel"])
    return lambda y: ng.conv(y, K)


def set_fast():
    """NG1 in the Fast tier (band slot), vs P15 Fast."""
    c = {"Input": lambda x: x}
    for S in S_GRID:
        c[f"P15 Fast S{S}"] = ng.p15(S, True)
        c[f"NG1 Fast S{S}"] = ng.in_p15(ng1_hp(), S, True)
    return c


def set_final():
    """Held-out comparison (pre-registered in research/NG_RESEARCH.md): P15 HQ/Fast, NG1 HQ/Fast, B1n HQ, P11 HQ, USM, competitors."""
    from _p9_pareto import native
    c = {"Input": lambda x: x}
    for S in S_GRID:
        c[f"P15 HQ S{S}"] = ng.p15(S); c[f"NG1 HQ S{S}"] = ng.in_p15(ng1_hp(), S)
        c[f"P15 Fast S{S}"] = ng.p15(S, True); c[f"NG1 Fast S{S}"] = ng.in_p15(ng1_hp(), S, True)
        c[f"B1n HQ S{S}"] = ng.in_p15(ng.directional(), S)
    for a in (0.25, 0.5, 0.75, 1.0): c[f"USM1.0 a{a}"] = usm(1.0, a)
    c.update(set_comp())
    return c


SETS["fast"] = set_fast
SETS["final"] = set_final
