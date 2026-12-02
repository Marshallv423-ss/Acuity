"""W1: HUD/text and hard-edge preservation at matched scene intensity.
Backgrounds: dev-split real renders (CGVQD dev XeSS/spp/FRUC inputs, FH6 dev FSR 4 inputs). A synthetic game HUD is
composited over each (4x-supersampled AA: plain and outlined white text at 11-22 px, bold text, a 1 px border, compass
ticks, a ring icon, a 50% dark panel with text). The ideal sharpener leaves HUD pixels unchanged.
Per method: scene g_mid on the background alone (intensity), and on the composite the luma change in codes over HUD
pixels (mask dilated 2 px): RMS, p99, max. Methods are swept in strength and compared at matched scene g.
usage: python _w1_hud.py out.json [name prefixes...]"""
import json, sys
import numpy as np, torch
import torch.nn.functional as F
from PIL import Image, ImageDraw, ImageFont
import candidate_ref as cr
from candidate_ref import Controls, spatial
import _p9_pareto as pp
from common import q8
SHIP = pp.SHIP_BAND
cr.BAND = SHIP  # importing _p9_pareto sets BAND = None (P8); restore the shipping band


def hud_layer(h, w, seed=0):
    """RGBA HUD at 4x, downsampled with a box filter (typical AA); returns (rgb, alpha) as float arrays."""
    S = 4; im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    f = lambda px, bold=False: ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf", px * S)
    d.rectangle((10 * S, 300 * S, 300 * S, 360 * S), fill=(0, 0, 0, 128))  # panel
    d.text((18 * S, 306 * S), "Quest: Find the Dawnwalker", font=f(16), fill=(235, 235, 235, 255))
    d.text((18 * S, 330 * S), "[E] Interact   Gold 1250", font=f(13), fill=(230, 210, 140, 255))
    for i, (px, bold) in enumerate(((11, False), (14, True), (18, False), (22, False))):
        y = 12 + 34 * i; txt = "Health 87/100  Stamina 64"
        for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):  # outlined text (common in games)
            d.text(((14 + ox) * S, (y + oy) * S), txt, font=f(px, bold), fill=(10, 10, 10, 255))
        d.text((14 * S, y * S), txt, font=f(px, bold), fill=(245, 245, 245, 255))
    d.rectangle((300 * S, 20 * S, 460 * S, 60 * S), outline=(220, 200, 120, 255), width=S)  # 1 px border
    for i in range(17):  # compass ticks
        x = 300 + 10 * i; d.line((x * S, 70 * S, x * S, (78 if i % 4 else 86) * S), fill=(240, 240, 240, 255), width=S)
    d.ellipse((380 * S, 380 * S, 440 * S, 440 * S), outline=(255, 255, 255, 255), width=2 * S)  # ring icon
    d.text((150 * S, 440 * S), "Subtitle: We ride at dawn.", font=f(15), fill=(255, 255, 255, 255))
    a = np.asarray(im, np.float32).reshape(h, S, w, S, 4).mean((1, 3)) / 255
    return a[..., :3] / np.maximum(a[..., 3:], 1e-6), a[..., 3]


def backgrounds():
    import p9_data, fh6_data
    for key, d, _ in p9_data.load("dev", 2):
        for i in range(min(2, d.shape[0])): yield f"cgvqd_{key.split('/')[0]}_{i}", d[i:i + 1, :3, :480, :480]
    for key, d, _ in fh6_data.load("fh6_dev", 2):
        for i in range(d.shape[0]): yield f"{key.split('/')[1][:7]}_{i}", d[i:i + 1, :3, :480, :480]


def methods():
    c = {}
    def ship(S, fast, contrast=None):
        def f(x):
            cr.BAND, cr.BAND_CONTRAST = SHIP, contrast
            try: return spatial(x, Controls(strength=S), fast)
            finally: cr.BAND, cr.BAND_CONTRAST = SHIP, None
        return f
    def p8(S, fast):
        def f(x):
            cr.BAND = None
            try: return spatial(x, Controls(strength=S), fast)
            finally: cr.BAND = SHIP
        return f
    for S in (0.4, 0.8, 1.2, 1.6, 2.4, 4.0):
        c[f"P11 HQ S{S}"] = ship(S, False); c[f"P11 Lite S{S}"] = ship(S, 2); c[f"P8 HQ S{S}"] = p8(S, False)
        for c0, pw in ((0.15, 2), (0.25, 2), (0.35, 2), (0.25, 1)):
            c[f"H24 c{c0}p{pw} HQ S{S}"] = ship(S, False, (c0, pw))
            c[f"H24 c{c0}p{pw} Lite S{S}"] = ship(S, 2, (c0, pw))
    for a in (0.25, 0.5, 0.75, 1.0): c[f"USM1.0 a{a}"] = pp.usm(1.0, a)
    for s in (0.25, 0.5, 1.0): c[f"AMD CAS {s}"] = pp.native("AMD CAS", (s,))
    for s in (1.0, 0.5, 0.0): c[f"RCAS {s}"] = pp.native("RCAS", (s, False))
    for s in (0.25, 0.5, 1.0): c[f"NIS {s}"] = pp.native("NIS", (s,))
    for s in (0.35, 0.65, 1.25): c[f"LumaSharpen {s}"] = pp.native("LumaSharpen", (s, 0.035, 1, 1.0))
    return c


@torch.inference_mode()
def main(out, names=None):
    L = lambda t: cr.perceptual_luma(t, 1)[0, 0]
    rgb, alpha = hud_layer(480, 480)
    hrgb = torch.from_numpy(rgb).permute(2, 0, 1)[None].cuda(); ha = torch.from_numpy(alpha)[None, None].cuda()
    mask = (F.max_pool2d((ha > 0.02).float(), 5, 1, 2)[0, 0] > 0)
    ms = methods()
    if names: ms = {k: v for k, v in ms.items() if any(k.startswith(n) for n in names)}
    rows = {}
    for key, bg in backgrounds():
        bg = q8(bg.cuda().clamp(0, 1)); comp = q8(bg * (1 - ha) + hrgb * ha)
        lb, lc = L(bg), L(comp)
        pm = pp.spec_power(lb, 0.10, 0.30); ph = pp.spec_power(lb, 0.40, 0.50)
        for name, fn in ms.items():
            yb, yc = q8(fn(bg)[:, :3].clamp(0, 1)), q8(fn(comp)[:, :3].clamp(0, 1))
            d = ((L(yc) - lc) * 255)[mask]
            rows.setdefault(name, []).append({"g_mid": float((pp.spec_power(L(yb), .1, .3) / pm).sqrt()), "g_hf": float((pp.spec_power(L(yb), .4, .5) / ph).sqrt()),
                                              "hud_rms": float(d.square().mean().sqrt()), "hud_p99": float(d.abs().quantile(0.99)), "hud_max": float(d.abs().max())})
        print(key, flush=True)
    res = {n: {k: float(np.mean([r[k] for r in v])) for k in v[0]} for n, v in rows.items()}
    json.dump(res, open(out, "w"), indent=1)
    for n, v in sorted(res.items(), key=lambda kv: kv[0]):
        print(f"{n:26s} g {v['g_mid']:.3f} ghf {v['g_hf']:.3f} hud rms {v['hud_rms']:.2f} p99 {v['hud_p99']:.1f} max {v['hud_max']:.1f}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:] or None)
