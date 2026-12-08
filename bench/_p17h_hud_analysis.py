"""W16 deep dive: is P17h's higher worst-pixel HUD change an isolated peak or a broader artefact?
Same HUD composite and backgrounds as _w1_hud.py (dev only). Each method's Strength is matched to a scene g_mid target
(mean over backgrounds, interpolated on a fine Strength grid). Then, per HUD pixel (mask dilated 2 px):
- excess = |change P17h| - |change P16| in 8-bit luma codes: quantiles and the share of pixels above 1/2/4/8 codes;
- the same per HUD element (text rows, outlined text, panel, border, compass ticks, ring, subtitle);
- LPIPS of each HUD crop against the unprocessed composite (how visible the change to the HUD is);
- the worst-excess pixel: where it is and its neighbourhood (crops written to research/claude_p17h_hud_crops.png).
usage: python _p17h_hud_analysis.py out.json [k]   (k: X2 band gain; the candidate is then P17h with gain k, still
labelled "P17h" in the output, and the crops go to <out>_crops.png)"""
import json, sys
import numpy as np, torch
import torch.nn.functional as F
from PIL import Image
import candidate_ref as cr
import ng_proto as ng
import p17_sets as p
import _p9_pareto as pp
import _w1_hud as w
from common import q8
import lpips

cr.BAND = pp.SHIP_BAND
L = lambda t: cr.perceptual_luma(t, 1)[0, 0]
METHODS = {"P16": lambda S: ng.p15(S), "P17h": lambda S: p._p17h(S)}
GRID = [round(0.5 + 0.1 * i, 1) for i in range(28)]  # 0.5 .. 3.2
TARGETS = (1.15, 1.25)
# element boxes (x0, y0, x1, y1) in the 480x480 HUD layer of _w1_hud.hud_layer
ELEMENTS = {"text rows (outlined)": (8, 6, 300, 150), "panel + panel text": (8, 298, 302, 362), "1 px border": (296, 16, 464, 64),
            "compass ticks": (296, 66, 470, 90), "ring icon": (376, 376, 444, 444), "subtitle": (146, 436, 400, 462)}


@torch.inference_mode()
def main(out):
    rgb, alpha = w.hud_layer(480, 480)
    hrgb = torch.from_numpy(rgb).permute(2, 0, 1)[None].cuda(); ha = torch.from_numpy(alpha)[None, None].cuda()
    mask = (F.max_pool2d((ha > 0.02).float(), 5, 1, 2)[0, 0] > 0)
    bgs = [(k, q8(b.cuda().clamp(0, 1))) for k, b in w.backgrounds()]
    # 1. Strength matched to scene g_mid (mean over backgrounds)
    S_at = {}
    for name, mk in METHODS.items():
        g = []
        for S in GRID:
            fn = mk(S); vals = []
            for _, bg in bgs:
                lb = L(bg); yb = q8(fn(bg)[:, :3].clamp(0, 1))
                vals.append(float((pp.spec_power(L(yb), .1, .3) / pp.spec_power(lb, .1, .3)).sqrt()))
            g.append(np.mean(vals))
        S_at[name] = {t: float(np.interp(t, g, GRID)) for t in TARGETS}
        print(name, "S at g", S_at[name], flush=True)
    lp = lpips.LPIPS(net="alex", verbose=False).cuda()
    res = {"strength_at_target": S_at, "targets": {}}
    worst = None
    for t in TARGETS:
        outs = {n: METHODS[n](S_at[n][t]) for n in METHODS}
        exc_all, d16_all, d17_all, per_el = [], [], [], {e: [] for e in ELEMENTS}
        lp_rows = {n: [] for n in METHODS}
        for key, bg in bgs:
            comp = q8(bg * (1 - ha) + hrgb * ha); lc = L(comp)
            y = {n: q8(f(comp)[:, :3].clamp(0, 1)) for n, f in outs.items()}
            d = {n: ((L(y[n]) - lc) * 255).abs() for n in y}
            exc = d["P17h"] - d["P16"]
            exc_all.append(exc[mask]); d16_all.append(d["P16"][mask]); d17_all.append(d["P17h"][mask])
            for e, (x0, y0, x1, y1) in ELEMENTS.items():
                m = torch.zeros_like(mask); m[y0:y1, x0:x1] = True; m &= mask
                per_el[e].append((exc[m], d["P16"][m], d["P17h"][m]))
            for n in y:
                for (x0, y0, x1, y1) in ELEMENTS.values():  # crops grown to >= 64 px (LPIPS needs it), clipped to the frame
                    cy, cx, hh, ww = (y0 + y1) // 2, (x0 + x1) // 2, max(y1 - y0, 64) // 2, max(x1 - x0, 64) // 2
                    y0, y1, x0, x1 = max(cy - hh, 0), min(cy + hh, 480), max(cx - ww, 0), min(cx + ww, 480)
                    a, b = y[n][..., y0:y1, x0:x1], comp[..., y0:y1, x0:x1]
                    lp_rows[n].append(float(lp(a * 2 - 1, b * 2 - 1)))
            v, i = exc.masked_fill(~mask, -1e9).flatten().max(0)
            if t == TARGETS[0] and (worst is None or float(v) > worst[0]):
                yy, xx = divmod(int(i), 480)
                worst = (float(v), key, yy, xx, comp, y["P16"], y["P17h"], float(d["P16"][yy, xx]), float(d["P17h"][yy, xx]))
        E = torch.cat(exc_all); D16 = torch.cat(d16_all); D17 = torch.cat(d17_all)
        r = {"hud_pixels": int(E.numel()),
             "excess_quantiles_codes": {q: float(E.quantile(q)) for q in (0.5, 0.9, 0.99, 0.999, 1.0)},
             "share_excess_gt": {k: float((E > k).float().mean()) for k in (1, 2, 4, 8)},
             "share_lower_than_p16_by_gt1": float((E < -1).float().mean()),
             "rms_p16": float(D16.square().mean().sqrt()), "rms_p17h": float(D17.square().mean().sqrt()),
             "p99_p16": float(D16.quantile(0.99)), "p99_p17h": float(D17.quantile(0.99)),
             "max_p16": float(D16.max()), "max_p17h": float(D17.max()),
             "lpips_hud_crops_vs_unprocessed": {n: float(np.mean(v)) for n, v in lp_rows.items()},
             "elements": {}}
        for e, rows in per_el.items():
            ee = torch.cat([a for a, _, _ in rows]); b16 = torch.cat([b for _, b, _ in rows]); b17 = torch.cat([c for _, _, c in rows])
            r["elements"][e] = {"pixels": int(ee.numel()), "share_excess_gt2": float((ee > 2).float().mean()), "excess_max": float(ee.max()),
                                "rms_p16": float(b16.square().mean().sqrt()), "rms_p17h": float(b17.square().mean().sqrt()),
                                "max_p16": float(b16.max()), "max_p17h": float(b17.max())}
        res["targets"][str(t)] = r
        print(f"g {t}: S P16 {S_at['P16'][t]:.2f} P17h {S_at['P17h'][t]:.2f} | rms {r['rms_p16']:.2f}/{r['rms_p17h']:.2f} p99 {r['p99_p16']:.1f}/{r['p99_p17h']:.1f} "
              f"max {r['max_p16']:.1f}/{r['max_p17h']:.1f} | excess q99 {r['excess_quantiles_codes'][0.99]:.2f} q999 {r['excess_quantiles_codes'][0.999]:.2f} "
              f"max {r['excess_quantiles_codes'][1.0]:.1f} | >2 codes {100 * r['share_excess_gt'][2]:.2f}% >4 {100 * r['share_excess_gt'][4]:.3f}% "
              f"| lower by >1 {100 * r['share_lower_than_p16_by_gt1']:.1f}% | LPIPS {r['lpips_hud_crops_vs_unprocessed']}", flush=True)
        for e, v in r["elements"].items():
            print(f"   {e:22s} rms {v['rms_p16']:.2f}/{v['rms_p17h']:.2f} max {v['max_p16']:.1f}/{v['max_p17h']:.1f} >2 codes {100 * v['share_excess_gt2']:.2f}% excess max {v['excess_max']:.1f}")
    # worst-excess pixel neighbourhood: input | P16 | P17h | |P17h - P16| x4, 40x40 at 8x
    v, key, yy, xx, comp, y16, y17, a16, a17 = worst
    res["worst_excess_pixel"] = {"background": key, "y": yy, "x": xx, "excess_codes": v, "change_p16": a16, "change_p17h": a17,
                                 "element": next((e for e, (x0, y0, x1, y1) in ELEMENTS.items() if x0 <= xx < x1 and y0 <= yy < y1), "other")}
    y0, x0 = min(max(yy - 20, 0), 440), min(max(xx - 20, 0), 440)
    crop = lambda t: t[0, :3, y0:y0 + 40, x0:x0 + 40]
    diff = ((crop(y17) - crop(y16)).abs() * 4).clamp(0, 1)
    tiles = [crop(comp), crop(y16), crop(y17), diff]
    img = torch.cat([F.pad(F.interpolate(c[None], scale_factor=8, mode="nearest")[0], (4, 4, 4, 4), value=0.5) for c in tiles], 2)
    crops = "research/claude_p17h_hud_crops.png" if K is None else out.replace(".json", "_crops.png")
    Image.fromarray((img.permute(1, 2, 0).cpu().numpy() * 255).round().astype(np.uint8)).save(crops)
    res["band_gain_k"] = K
    print("worst excess pixel", res["worst_excess_pixel"])
    json.dump(res, open(out, "w"), indent=1)


K = None
if __name__ == "__main__":
    if len(sys.argv) > 2:
        K = float(sys.argv[2]); METHODS["P17h"] = lambda S: p._p17h_k(S, K)
    main(sys.argv[1])
