"""P22: crop the worst overshoot-growth pixel of each split (input | A | B | reference | growth x8), 8x nearest upscale.
usage: python _p22_worstcrop.py outdir A.fx B.fx S split [split ...]"""
import os, sys
from pathlib import Path
import torch, torch.nn.functional as F
from PIL import Image
from _p9_pareto import data
from acuity_gpu import draw
from candidate_ref import Controls
from _p22_oorvis import excess


@torch.inference_mode()
def main(outdir, sa, sb, S, splits):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True); N = int(os.environ.get("P20_TILES", "16"))
    for split in splits:
        best = None; n = 0
        for grp, x, ref in data(split):
            for i in range(x.shape[0]):
                if n >= N: break
                xi, ri = x[i, :3], ref[i, :3]
                a = draw(xi, Controls(strength=S), compute=False, shader=Path(sa).resolve())[:3]
                b = draw(xi, Controls(strength=S), compute=False, shader=Path(sb).resolve())[:3]
                g = excess(b, ri) - excess(a, ri); g[:4] = g[-4:] = 0; g[:, :4] = g[:, -4:] = 0
                v = float(g.max())
                if best is None or v > best[0]:
                    k = int(g.argmax()); best = (v, k // g.shape[1], k % g.shape[1], xi, a, b, ri, g)
                n += 1
            if n >= N: break
        v, y, x0, xi, a, b, ri, g = best; R = 16
        H, W = g.shape; y0 = min(max(y - R, 0), H - 2 * R); x1 = min(max(x0 - R, 0), W - 2 * R)
        crop = lambda t: t[:, y0:y0 + 2 * R, x1:x1 + 2 * R].clamp(0, 1)
        gm = (g[y0:y0 + 2 * R, x1:x1 + 2 * R].clamp_min(0) * 8 / 255).clamp(0, 1).expand(3, -1, -1)
        row = torch.cat([crop(xi), crop(a), crop(b), crop(ri), gm], 2)
        row = F.interpolate(row[None], scale_factor=8, mode="nearest")[0]
        Image.fromarray((row.permute(1, 2, 0).cpu().numpy() * 255 + 0.5).astype("uint8")).save(out / f"{split}.png")
        print(f"{split}: worst growth {v:.1f} codes at ({y},{x0}); A {float(excess(a, ri)[y, x0]):.1f} -> B {float(excess(b, ri)[y, x0]):.1f}; "
              f"pixels within crop growing > 4 codes: {int((g[y0:y0 + 2 * R, x1:x1 + 2 * R] > 4).sum())}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5:])
