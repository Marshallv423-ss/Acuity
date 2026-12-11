"""P21: HUD / text preservation for shader variants on the GPU (pixel path). Same synthetic HUD and dev backgrounds as
_w1_hud.py. Per shader and Strength: scene g_mid on the background alone, and on the composite the luma change over HUD
pixels (mask dilated 2 px) in 8-bit codes: RMS, p99, max. Read-out at matched scene g_mid.
usage: python _p21_hud.py out.json name=shader.fx [...]"""
import json, sys
from pathlib import Path
import numpy as np, torch, torch.nn.functional as F
from _w1_hud import hud_layer, backgrounds
from _p9_pareto import spec_power
from acuity_gpu import draw
from candidate_ref import Controls
from common import q8

SS = (0.8, 1.2, 1.6, 2.0, 2.6, 3.2)
luma = lambda x: (0.2126 * x[:, 0] + 0.7152 * x[:, 1] + 0.0722 * x[:, 2])


@torch.inference_mode()
def main(out, shaders):
    rgb, a = hud_layer(480, 480)
    rgb = torch.tensor(rgb).permute(2, 0, 1)[None].cuda(); a = torch.tensor(a)[None, None].cuda()
    mask = F.max_pool2d((a > 0.02).float(), 5, 1, 2)[0, 0] > 0
    res = {}
    for name, sh in shaders:
        rows = {S: {"g": [], "rms": [], "p99": [], "max": []} for S in SS}
        for key, bg in backgrounds():
            bg = bg.cuda().float().clamp(0, 1); comp = q8(bg * (1 - a) + rgb * a)
            pin = spec_power(luma(bg), 0.10, 0.30)
            for S in SS:
                yb = q8(draw(bg[0], Controls(strength=S), compute=False, shader=Path(sh).resolve())[:3].clamp(0, 1)[None])
                yc = q8(draw(comp[0], Controls(strength=S), compute=False, shader=Path(sh).resolve())[:3].clamp(0, 1)[None])
                d = (255 * (luma(yc) - luma(comp)))[0][mask].abs()
                r = rows[S]
                r["g"].append(float((spec_power(luma(yb), 0.10, 0.30) / pin).sqrt().mean()))
                r["rms"].append(float(d.square().mean().sqrt())); r["p99"].append(float(d.quantile(0.99))); r["max"].append(float(d.max()))
        res[name] = {S: {k: float(np.mean(v)) for k, v in r.items()} for S, r in rows.items()}
        json.dump(res, open(out, "w"), indent=1)
    base = next(iter(res))
    for name, v in res.items():
        line = []
        for g in (1.15, 1.25, 1.35):
            gs = [v[S]["g"] for S in SS]
            if not gs[0] <= g <= gs[-1]: continue
            m = {k: np.interp(g, gs, [v[S][k] for S in SS]) for k in ("rms", "p99", "max")}
            line.append(f"g{g}: rms {m['rms']:.2f} p99 {m['p99']:.1f} max {m['max']:.1f}")
        print(f"{name:10s}", " | ".join(line), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], [a.split("=", 1) for a in sys.argv[2:]])
