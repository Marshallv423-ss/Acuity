"""P20 H9 screening (no shader): a temporal HUD cue. A HUD is composited after upscaling, so its pixels are bit-identical
from frame to frame while the scene behind and around it changes (camera motion, TAAU jitter). Cue at pixel p, frame t:
  static(q) = 8-bit luma at q equal in t and t-1;  ctx = fraction of changed texels in p's 16x16 tile (current frame);
  flag(p) = (number of static texels in p's 3x3 >= k) and ctx >= f0.
Data: the _p18_temporal QRISP TAAU segments (3 still, 12 moving) with _w1_hud.py's synthetic HUD composited over each
frame (alpha from 4x supersampling). Reported per (k, f0): HUD zone recall (pixels within 2 px of HUD alpha > 0.02, where
sharpening changes the HUD and its halo), and scene false-positive rate (pixels farther than 4 px from the HUD whose 3x3
luma range exceeds 8 codes, where sharpening acts), frames FIRST..LAST.
Limitation: the TAAU is simulated with jitter on every frame, so scene texels rarely stay bit-identical; real native
(no-AA) rendering or a fully converged TAA would raise false positives on static geometry with a moving context.
usage: python _p20_hudcue.py out.json"""
import json, sys
from pathlib import Path
import numpy as np, torch
import torch.nn.functional as F
from _th_eval import segments, FIRST
from qrisp_train_data import SPLITS, LAST
from _p17m3_engine_mv import taau_frames, DEV
from methods import luma
from _w1_hud import hud_layer

KS, FS = (1, 3, 5, 9), (0.0, 0.25, 0.5)

def box(x, r):  # sum over (2r+1)^2 window, replicate edges
    return F.avg_pool2d(F.pad(x[None, None].float(), (r, r, r, r), mode="replicate"), 2 * r + 1, 1)[0, 0] * (2 * r + 1) ** 2

def main(out):
    res = json.load(open(out)) if Path(out).exists() else {}
    cals = {}
    for split, (scenes, calf) in SPLITS.items():
        c = json.load(open(Path(__file__).parent / "research" / calf)); cals.update({s: c[s] for s in scenes})
    for kind in ("still", "moving"):
        for scene, seg in list(segments(kind))[::5 if kind == "moving" else 1]:
            key = f"{kind} {scene}/{seg}"
            if key in res: continue
            fr = taau_frames(scene, seg, cals[scene], LAST - FIRST + 2)
            H, W = fr[LAST].shape[-2:]
            rgb, a = hud_layer(H, W)
            rgb = torch.from_numpy(rgb).float().permute(2, 0, 1).to(DEV); a = torch.from_numpy(a).float().to(DEV)
            zone = box(a > 0.02, 2) > 0; far = box(a > 0.02, 4) == 0
            L = {}
            for t in sorted(fr):
                if t < FIRST - 1: continue
                comp = (rgb * a + fr[t].clamp(0, 1) * (1 - a))
                L[t] = (luma(comp[None])[0, 0] * 255).round()
            acc = {}
            for t in range(FIRST, LAST + 1):
                st = (L[t] == L[t - 1]).float()
                ch = 1 - st
                ctx = F.avg_pool2d(F.pad(ch[None, None], (0, (-W) % 16, 0, (-H) % 16), value=1.0), 16)[0, 0]
                ctx = ctx.repeat_interleave(16, 0).repeat_interleave(16, 1)[:H, :W]
                n3 = box(st, 1)
                rng = F.max_pool2d(L[t][None, None], 3, 1, 1)[0, 0] + F.max_pool2d(-L[t][None, None], 3, 1, 1)[0, 0]
                active = far & (rng > 8)
                for k in KS:
                    for f0 in FS:
                        flag = (n3 >= k) & (ctx >= f0)
                        r = acc.setdefault(f"k{k} f{f0}", [0.0, 0.0, 0.0, 0.0])
                        r[0] += float((flag & zone).sum()); r[1] += float(zone.sum())
                        r[2] += float((flag & active).sum()); r[3] += float(active.sum())
            res[key] = {c: {"recall": v[0] / max(v[1], 1), "fp": v[2] / max(v[3], 1)} for c, v in acc.items()}
            print(key, " ".join(f"{c}: {v['recall']:.3f}/{v['fp']:.4f}" for c, v in res[key].items() if c in ("k1 f0.25", "k3 f0.25", "k5 f0.5", "k9 f0.5")), flush=True)
            json.dump(res, open(out, "w"), indent=1)

if __name__ == "__main__":
    main(sys.argv[1])
