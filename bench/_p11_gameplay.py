"""Dawnwalker gameplay frames (pairs 14, 15; captured in-game at Custom S4): mirror check, then P11 vs P8 offline
at the same settings on the Before frames (the mirror reproduces the game, see _p11_ingame_repro.py).
Regions: whole frame (minus the 16-row debug line), HUD boxes, and a scene box without HUD.
-> research/claude_p11_gameplay.json, research/ingame/p11/gameplay_crops.png"""
import glob, json
from pathlib import Path
import numpy as np, torch
from PIL import Image, ImageDraw
import candidate_ref as cr
from candidate_ref import Controls, spatial
from _p9_pareto import spec_power, SHIP_BAND
from common import q8
D = Path(__file__).parent / "research" / "ingame" / "p11"
HUD = [(80, 18, 1000, 90), (960, 40, 1280, 230), (0, 500, 420, 720), (980, 500, 1280, 720)]  # x0, y0, x1, y1 (1280x720)
SCENE = (420, 120, 980, 560)


def load(p): return torch.from_numpy(np.asarray(Image.open(p).convert("RGB"), np.float32) / 255).permute(2, 0, 1)[None].cuda()
def L(t): return cr.perceptual_luma(t, 1)[0, 0]


def run(x, S=None, preset=0, band=True):
    cr.BAND = SHIP_BAND if band else None
    try: return q8(spatial(x, Controls(preset=preset, strength=S if S else 0.8), False))
    finally: cr.BAND = SHIP_BAND


def stats(x, y):
    lx, ly = L(x)[16:], L(y)[16:]
    hud = torch.zeros_like(lx, dtype=torch.bool)
    for x0, y0, x1, y1 in HUD: hud[max(y0 - 16, 0):y1 - 16, x0:x1] = True
    sx = lambda t: t[SCENE[1] - 16:SCENE[3] - 16, SCENE[0]:SCENE[2]]
    d = (ly - lx) * 255
    p = torch.nn.functional.pad(lx[None, None], (1, 1, 1, 1), mode="replicate").unfold(2, 3, 1).unfold(3, 3, 1).reshape(*lx.shape, 9)
    over = (torch.clamp(ly - p.amax(-1), min=0) + torch.clamp(p.amin(-1) - ly, min=0)) * 255
    g = lambda a, b, lo, hi: float((spec_power(b, lo, hi) / spec_power(a, lo, hi)).sqrt())
    return {"g_mid": g(lx, ly, .1, .3), "g_hf": g(lx, ly, .4, .5), "scene_g_mid": g(sx(lx), sx(ly), .1, .3), "scene_g_hf": g(sx(lx), sx(ly), .4, .5),
            "change_rms": float(d.square().mean().sqrt()), "scene_change_rms": float(sx(d).square().mean().sqrt()),
            "hud_change_rms": float(d[hud].square().mean().sqrt()), "hud_max_abs": float(d[hud].abs().max()),
            "overshoot_px_ge2": float((over >= 2).float().mean())}


cr.BAND = SHIP_BAND
out, crops = {}, []
for n in (14, 15):
    b = glob.glob(str(D / f"*_{n} Before.png"))[0]; x, a = load(b), load(b.replace(" Before", " After"))
    m = run(x, 4.0); dg, dm = (L(a) - L(x))[16:], (L(m) - L(x))[16:]
    rec = {"mirror_vs_game_S4": {"corr": float((dg * dm).sum() / (dg.norm() * dm.norm())), "norm_ratio": float(dm.norm() / dg.norm())},
           "game_S4": stats(x, a)}
    for name, kw in (("P11 S0.8", dict(S=0.8)), ("P11 Preset4", dict(preset=4)), ("P11 S1.6", dict(S=1.6)), ("P11 S4", dict(S=4.0)),
                     ("P8 S0.8", dict(S=0.8, band=False)), ("P8 Preset4", dict(preset=4, band=False)), ("P8 S4", dict(S=4.0, band=False))):
        y = run(x, **kw); rec[name] = stats(x, y)
        if n == 15 and name in ("P8 S4", "P11 Preset4", "P11 S0.8"): crops.append((name, y))
    out[n] = rec
    print(n, "mirror", {k: round(v, 3) for k, v in rec["mirror_vs_game_S4"].items()})
    for k, v in rec.items():
        if k != "mirror_vs_game_S4": print(f"  {k:12s} " + " ".join(f"{kk} {vv:.3f}" for kk, vv in v.items()))
    if n == 15: crops.insert(0, ("Input", x))
(Path(__file__).parent / "research" / "claude_p11_gameplay.json").write_text(json.dumps(out, indent=1))
boxes = [(900, 380, 1180, 540), (960, 40, 1240, 120)]  # trees/roofs; quest HUD text
rows = []
for name, t in crops:
    row = [np.kron(t[0, :, y0:y1, x0:x1].permute(1, 2, 0).cpu().numpy() ** (1 / 1.5), np.ones((2, 2, 1))) for x0, y0, x1, y1 in boxes]
    h = max(r.shape[0] for r in row)
    row = np.concatenate([np.pad(r, ((0, h - r.shape[0]), (0, 4), (0, 0))) for r in row], 1)
    im = Image.fromarray((row * 255).astype(np.uint8)); ImageDraw.Draw(im).text((4, 4), name, fill=(255, 255, 0)); rows.append(np.asarray(im))
Image.fromarray(np.concatenate(rows, 0)).save(D / "gameplay_crops.png")
