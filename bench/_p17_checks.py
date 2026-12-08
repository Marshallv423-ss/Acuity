"""P17 artefact checks on dev material (same protocols as _ng_checks.py: edge/noise/texture probes, synthetic HUD,
FH6 temporal shimmer), for P16 and the P17 candidates at a Strength sweep; compare at matched intensity.
Usage: python _p17_checks.py <probes|hud|temporal> <out.json> [final]
"final": P16 vs frozen P17c and its two components (criterion 4 in research/P17_RESEARCH.md)."""
import sys
import candidate_ref as cr
import ng_proto as ng
import _ng_checks as nc
import p17_sets as p


def methods():
    c = {}
    for S in (0.4, 0.8, 1.2, 1.6, 2.4, 3.2):
        c[f"P16 HQ S{S}"] = ng.p15(S)
        c[f"SP0.5 S{S}"] = p.with_toggles(ng.p15(S), LIMIT_SP=(0.8, 0.5))
        c[f"SP1.0 S{S}"] = p.with_toggles(ng.p15(S), LIMIT_SP=(0.8, 1.0))
        c[f"D2 t0.33 S{S}"] = ng.in_p15(p.tangent_smoothed(t=0.33), S)
    return c


def methods_final():
    c = {}
    for S in (0.4, 0.8, 1.2, 1.6, 2.4, 3.2):
        c[f"P16 HQ S{S}"] = ng.p15(S)
        c[f"P17c HQ S{S}"] = p.combo(S, ((3.0, 0.33),), 2.0, sp=1.0)
        c[f"D r3p2 S{S}"] = p.combo(S, ((3.0, 0.33),), 2.0)
        c[f"SPg1.0 S{S}"] = p.with_toggles(ng.p15(S), LIMIT_SP=(0.8, 1.0, True))
    return c


def methods_d7():
    c = {}
    for S in (0.4, 0.8, 1.2, 1.6, 2.4, 3.2):
        c[f"P16 HQ S{S}"] = ng.p15(S)
        c[f"D r3p2 S{S}"] = p.combo(S, ((3.0, 0.33),), 2.0)
        for cap in (1.0, 1.25): c[f"D7 cap{cap} S{S}"] = ng.in_p15(p.tangent_capped(cap=cap), S)
    return c


def methods_d9():
    c = {}
    for S in (0.4, 0.8, 1.2, 1.6, 2.4, 3.2):
        band = ng.in_p15(p.tangent_capped(cap=1.25), S)
        c[f"P16 HQ S{S}"] = ng.p15(S)
        c[f"D7 cap1.25 S{S}"] = band
        c[f"D7+D8 r2 S{S}"] = p.with_toggles(band, DETAIL_HP=p.tangent_map(taps=((2.0, 0.33),)))
        c[f"D7+D8 soft S{S}"] = p.with_toggles(band, DETAIL_HP=p.tangent_map(taps=((2.0, 0.2),), power=4.0))
    return c


def methods_d10():
    c = {}
    soft = lambda: p.tangent_map(taps=((2.0, 0.2),), power=4.0)
    for S in (0.4, 0.8, 1.2, 1.6, 2.4, 3.2):
        c[f"P16 HQ S{S}"] = ng.p15(S)
        c[f"D7+D8 soft S{S}"] = p.with_toggles(ng.in_p15(p.tangent_capped(cap=1.25), S), DETAIL_HP=soft())
        c[f"local D7+D8 soft S{S}"] = p.with_toggles(ng.in_p15(p.local_tensor(p.tangent_capped(cap=1.25)), S), DETAIL_HP=p.local_tensor(soft()))
    return c


def methods_d11():
    c = {}
    for S in (0.4, 0.8, 1.2, 1.6, 2.4, 3.2):
        c[f"P16 HQ S{S}"] = ng.p15(S)
        for name, (cap, dm) in p.d11_variants().items():
            c[f"{name} S{S}"] = p.with_toggles(ng.in_p15(p.local_tensor(p.tangent_capped(cap=cap)), S), DETAIL_HP=p.local_tensor(dm()))
    return c


def methods_s2():
    c = {}
    for S in (0.4, 0.8, 1.2, 1.6, 2.4, 3.2):
        c[f"P16 HQ S{S}"] = ng.p15(S)
        c[f"P17f S{S}"] = p._p17f(S)
        c[f"P17f gate1.2-1.6 S{S}"] = p.soft_gated(1.2, 1.6)(ng.in_p15(p.local_tensor(p.tangent_capped(cap=1.25)), S))
    return c


nc.methods = {"s2": methods_s2, "final": methods_final, "d7": methods_d7, "d9": methods_d9, "d10": methods_d10, "d11": methods_d11}.get(sys.argv[3] if len(sys.argv) > 3 else "", methods)

if __name__ == "__main__":
    {"probes": nc.probes, "hud": nc.hud, "temporal": nc.temporal}[sys.argv[1]](sys.argv[2])
