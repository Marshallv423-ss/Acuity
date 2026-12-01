"""Phase 9, gain budget: correction magnitude after each attenuation stage of the exact P8 mirror (HQ, defaults),
on real XeSS output (dev) and BSDS val families. Captures analyze() locals by re-executing its source with a
capture line before return. -> research/claude_p9_budget.json"""
import inspect, json, sys, torch
import candidate_ref as cr
from candidate_ref import Controls
src = inspect.getsource(cr.analyze).replace("    return c, delta, confidence, span", "    CAP.update(locals())\n    return c, delta, confidence, span")
ns = dict(vars(cr)); ns["CAP"] = CAP = {}
exec(src, ns)
analyze = ns["analyze"]
def rms(x, w=None): return float(x.square().mean().sqrt())
def stages(img, controls=Controls(), fast=False):
    CAP.clear()
    c, delta, conf, *_ = analyze(img, controls, fast, 1)
    L = CAP
    detail = L["k1"] * L["near"] + L["k2"] * L["diag"] + L["k3"] * L["far"]
    m = L["m"] if torch.is_tensor(L["m"]) else torch.tensor(float(L["m"]), device=img.device)
    s0 = L["strength"] * m * detail
    nyq = 1 - L["stability"] * cr.protection_scale(img, 1) * L["nyquist"]
    conff = L["base"] + (1 - L["base"]) * L["confidence"]
    sup = L["support"] if torch.is_tensor(L["support"]) else torch.ones_like(detail)
    s1 = s0 * nyq; s2 = s1 * conff; s3 = s2 * sup
    out = cr.apply(img, c, delta, conf, 1, 0)
    applied = cr.perceptual_luma(out, 1) - c
    # Isolated factors (mean multiplier, energy-weighted by the raw correction s0^2) and redundancy.
    wts = s0.square()
    def wmean(f): return float((f * wts).sum() / wts.sum())
    sat = (delta.abs() / s3.abs().clamp_min(1e-9))
    return {"rms_raw": rms(s0), "rms_after_nyquist": rms(s1), "rms_after_confidence": rms(s2), "rms_after_support": rms(s3),
            "rms_after_limiter": rms(delta), "rms_applied": rms(applied),
            "w_nyquist": wmean(nyq), "w_confidence": wmean(conff), "w_support": wmean(sup), "w_limiter": wmean(sat.clamp(0, 1)),
            "frac_limited_below_0.5": float(((sat < 0.5) & (s3.abs() > 1e-3)).float().sum() / (s3.abs() > 1e-3).float().sum())}
def agg(rows):
    return {k: sum(r[k] for r in rows) / len(rows) for k in rows[0]}
@torch.inference_mode()
def main():
    out = {}
    import p9_data
    rows = {}
    for key, dist, ref in p9_data.load("dev", 2):
        grp = key.split("/")[0]
        rows.setdefault(grp, []).append(stages(dist.cuda()))
    for g, r in rows.items(): out["real/" + g] = agg(r)
    from benchmark_spatial import datasets
    ids, truth, inputs = datasets("val", 16)
    fam = {}
    for family, name, x in inputs:
        for i in range(0, x.shape[0], 8):
            fam.setdefault(family, []).append(stages(x[i:i + 8].cuda()))
    for f, r in fam.items(): out["bsds/" + f] = agg(r)
    json.dump(out, open("research/claude_p9_budget.json", "w"), indent=1)
    keys = list(next(iter(out.values())))
    print(f"{'set':22s} " + " ".join(f"{k.replace('rms_','').replace('after_','>')[:10]:>10s}" for k in keys))
    for k, v in out.items(): print(f"{k:22s} " + " ".join(f"{v[q]:10.4f}" for q in keys))
main()
