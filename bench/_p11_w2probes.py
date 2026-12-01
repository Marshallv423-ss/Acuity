"""W2 probes: HUD/text and aliased patterns with the band term active (P11 HQ/Lite) vs P8 (no band) and USM.
HUD/text: anti-aliased Arial text and UI lines over flat and textured backgrounds; ideal output = input (HUD is drawn sharp).
Alias: point-sampled (no AA) rotated gratings at 0.30-0.45 c/px vs the same gratings box-filtered (AA); a good
sharpener amplifies the AA (legit) pattern no more than needed and the aliased one as little as possible.
-> research/claude_p11_w2probes.json"""
import json, math
import numpy as np, torch
from PIL import Image, ImageDraw, ImageFont
import candidate_ref as cr
from candidate_ref import Controls, spatial
from common import q8
from _p9_pareto import spec_power, usm, SHIP_BAND
H, W = 360, 640


def tensor(a): return torch.from_numpy(np.asarray(a, np.float32) / 255).permute(2, 0, 1)[None].cuda()


def hud(bg):
    rng = np.random.default_rng(1)
    if bg == "flat":
        base = np.full((H, W, 3), 70, np.uint8)
    else:  # soft natural-like texture: smoothed noise, mid contrast
        n = torch.from_numpy(rng.standard_normal((1, 1, H, W)).astype(np.float32))
        n = torch.nn.functional.avg_pool2d(torch.nn.functional.pad(n, (3, 3, 3, 3), mode="reflect"), 7, 1)
        n = (n - n.mean()) / n.std()
        base = np.clip(90 + 25 * n[0, 0].numpy(), 0, 255).astype(np.uint8)[..., None].repeat(3, 2)
    im = Image.fromarray(base); d = ImageDraw.Draw(im)
    for i, sz in enumerate((11, 14, 18, 24)):
        f = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", sz)
        d.text((12, 12 + 70 * i), "Health 87/100  Quest: Find the Dawnwalker  [E] Interact", font=f, fill=(235, 235, 235))
    d.rectangle((420, 300, 620, 312), outline=(220, 200, 120)); d.line((420, 330, 620, 345), fill=(240, 240, 240), width=1)
    mask = np.abs(np.asarray(im, np.int16) - base.astype(np.int16)).max(2) > 0
    m = torch.from_numpy(mask)
    near = torch.nn.functional.max_pool2d(m[None, None].float(), 5, 1, 2)[0, 0] > 0
    return tensor(im), near.cuda()


def grating(f, ang, aa):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    c, s = math.cos(ang), math.sin(ang)
    if aa:  # 4x4 supersampled box filter
        acc = 0
        for oy in range(4):
            for ox in range(4):
                u = (xx + (ox + 0.5) / 4) * c + (yy + (oy + 0.5) / 4) * s
                acc = acc + np.sin(2 * math.pi * f * u)
        v = acc / 16
    else:
        v = np.sin(2 * math.pi * f * ((xx + 0.5) * c + (yy + 0.5) * s))
    a = np.clip(128 + 40 * v, 0, 255).astype(np.uint8)[..., None].repeat(3, 2)
    return tensor(a)


def ship(S, fast):
    def fn(x):
        cr.BAND = SHIP_BAND
        try: return spatial(x, Controls(strength=S), fast)
        finally: cr.BAND = None
    return fn


def p8(S, fast): return lambda x: spatial(x, Controls(strength=S), fast)


C = {}
for S in (0.8, 1.6, 4.0):
    C[f"P11 HQ S{S}"] = ship(S, False); C[f"P8 HQ S{S}"] = p8(S, False); C[f"P11 Lite S{S}"] = ship(S, 2)
for a in (0.25, 0.5): C[f"USM1.0 a{a}"] = usm(1.0, a)
L = lambda t: cr.perceptual_luma(t, 1)[0, 0]
out = {}
with torch.no_grad():
    for name, fn in C.items():
        r = {}
        for bg in ("flat", "texture"):
            x, near = hud(bg); y = q8(fn(x)); d = (L(y) - L(x)) * 255
            r[f"hud_{bg}_rms_near_text"] = float(d[near].square().mean().sqrt())
            r[f"hud_{bg}_max_abs"] = float(d[near].abs().max())
            r[f"hud_{bg}_rms_background"] = float(d[~near].square().mean().sqrt())
        sel = []
        for f in (0.30, 0.38, 0.45):
            for ang in (0.0, 0.35, 0.79):
                ga = []
                for aa in (True, False):
                    x = grating(f, ang, aa); y = q8(fn(x))
                    ga.append(float((spec_power(L(y), 0.05, 0.5) / spec_power(L(x), 0.05, 0.5)).sqrt()))
                sel.append(ga)
        sel = np.array(sel)
        r["grating_gain_aa_mean"] = float(sel[:, 0].mean()); r["grating_gain_aliased_mean"] = float(sel[:, 1].mean())
        x, _ = hud("texture"); mreg, _ = cr.regional(x, 1); r["hud_texture_w_mean"] = float(((mreg - 0.5) / 0.5).clamp(0, 1).mean())
        out[name] = r
        print(f"{name:14s} " + " ".join(f"{k.replace('hud_', '').replace('grating_gain_', 'g_')} {v:.3f}" for k, v in r.items()), flush=True)
json.dump(out, open("research/claude_p11_w2probes.json", "w"), indent=1)
