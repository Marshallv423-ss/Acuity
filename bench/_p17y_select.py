"""Y4 (local selection, development data only): could a per-region choice between P16 and D7 (P16 + capped tangent
band term, local tensor) beat both, and does a cheap input cue predict the winner consistently across data sets?
Per family: each method's Strength is matched to family-mean g_mid 1.15 (and 1.25) on a Strength grid; then per tile
delta = LPIPS(D7) - LPIPS(P16). Per tile cues from the input only: median regional m, mean structure coherence,
input spectral slope hf/mid. Reports per set: mean delta, the oracle gain of per-tile choice, rank correlation of delta
with each cue, and a leave-one-set-out test: a cue threshold (and side) chosen on the other sets, applied to the held-out
set. -> research/claude_p17y_select.json"""
import json
import numpy as np, torch
import candidate_ref as cr
import ng_proto as ng
import p17_sets as p
from _p9_pareto import data, spec_power
from methods import luma
from common import q8
from restoration_metrics import ImageMetrics

SPLITS = ("qrisp_test", "arm_nss", "val", "dev", "fh6_dev", "bsds_val")
GRID = (0.3, 0.5, 0.8, 1.1, 1.5, 2.0, 2.6, 3.2)
TARGETS = (1.15, 1.25)
METHODS = {"P16": lambda S: ng.p15(S), "D7": lambda S: ng.in_p15(p.local_tensor(p.tangent_capped(cap=1.25)), S)}


def gmid(x, y):
    lx, ly = luma(x[:, :3])[:, 0], luma(y[:, :3])[:, 0]
    return (spec_power(ly, .1, .3) / spec_power(lx, .1, .3)).sqrt()


def cues(x):
    lx = luma(x[:, :3])[:, 0]
    m = torch.stack([cr.regional(t[None], 1)[0].flatten().median() for t in x])
    coh = ng.structure(ng.ylum(x))[2].flatten(1).mean(1)
    slope = (spec_power(lx, .3, .5) / spec_power(lx, .1, .3)).log()
    return {"m": m.cpu().numpy(), "coh": coh.cpu().numpy(), "slope": slope.cpu().numpy()}


def rank_corr(a, b):
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1]) if len(a) > 2 else float("nan")


@torch.inference_mode()
def main():
    im = ImageMetrics("cuda", dists=False)
    res = {}
    for sp in SPLITS:
        rows = {t: {"delta": [], "base": [], "cue": {"m": [], "coh": [], "slope": []}} for t in TARGETS}
        for grp, x, ref in data(sp):
            g = {n: [float(gmid(x, q8(f(S)(x)[:, :3].clamp(0, 1))).mean()) for S in GRID] for n, f in METHODS.items()}
            c = cues(x)
            for t in TARGETS:
                lp = {}
                for n, f in METHODS.items():
                    S = float(np.interp(t, g[n], GRID))
                    y = q8(f(S)(x)[:, :3].clamp(0, 1))
                    lp[n] = torch.as_tensor(im.score(y, ref[:, :3])["lpips"]).float().flatten().cpu().numpy()
                rows[t]["delta"] += list(lp["D7"] - lp["P16"]); rows[t]["base"] += list(lp["P16"])
                for k in c: rows[t]["cue"][k] += list(c[k])
            print(sp, grp, "tiles", x.shape[0], flush=True)
        res[sp] = rows
    out = {}
    for t in TARGETS:
        tt = str(t); out[tt] = {"per_set": {}, "loso": {}}
        for sp, rows in res.items():
            d, b = np.array(rows[t]["delta"]), np.array(rows[t]["base"])
            out[tt]["per_set"][sp] = {"tiles": len(d), "mean_rel_pct": 100 * d.mean() / b.mean(),
                                      "oracle_rel_pct": 100 * np.minimum(d, 0).mean() / b.mean(), "d7_wins": float((d < 0).mean()),
                                      "rank_corr": {k: rank_corr(d, np.array(v)) for k, v in rows[t]["cue"].items()}}
        for k in ("m", "coh", "slope"):  # leave one set out: threshold + side chosen on the rest
            for sp in res:
                tr = [s for s in res if s != sp]
                cv = np.concatenate([rows_[t]["cue"][k] for s, rows_ in res.items() if s in tr])
                dv = np.concatenate([res[s][t]["delta"] for s in tr]); bv = np.concatenate([res[s][t]["base"] for s in tr])
                best = (0.0, None, None)
                for th in np.quantile(cv, np.linspace(0.05, 0.95, 19)):
                    for side in (1, -1):
                        use = side * (cv - th) > 0
                        gain = np.where(use, dv, 0).mean() / bv.mean()
                        if gain < best[0]: best = (gain, float(th), side)
                h = res[sp][t]; hc, hd, hb = np.array(h["cue"][k]), np.array(h["delta"]), np.array(h["base"])
                if best[1] is None: sel = 0.0
                else: sel = 100 * np.where(best[2] * (hc - best[1]) > 0, hd, 0).mean() / hb.mean()
                out[tt]["loso"].setdefault(k, {})[sp] = {"held_out_rel_pct": float(sel), "threshold": best[1], "side": best[2],
                                                         "train_rel_pct": 100 * best[0]}
    for tt, o in out.items():
        print("== g_mid", tt)
        for sp, v in o["per_set"].items():
            print(f"  {sp:10s} n {v['tiles']:4d} D7 {v['mean_rel_pct']:+.2f}% oracle {v['oracle_rel_pct']:+.2f}% wins {v['d7_wins']:.2f} "
                  + " ".join(f"r_{k} {r:+.2f}" for k, r in v["rank_corr"].items()))
        for k, v in o["loso"].items():
            print(f"  LOSO {k:5s}", " ".join(f"{sp}:{x['held_out_rel_pct']:+.2f}" for sp, x in v.items()))
    json.dump({"targets": out}, open("research/claude_p17y_select.json", "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
