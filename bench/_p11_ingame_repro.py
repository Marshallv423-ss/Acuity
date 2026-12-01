"""Does the offline mirror (spatial path) reproduce the in-game After from the Before PNG? Tests SDR vs HDR10 interpretation."""
import glob, json, re, sys
from pathlib import Path
import numpy as np, torch
from PIL import Image
import candidate_ref as cr
D = Path(__file__).parent / "research" / "ingame" / "p11"
S = {range(1, 5): dict(preset=4), range(5, 8): dict(strength=0.8), range(8, 11): dict(strength=1.63), range(11, 14): dict(strength=4.0)}
def load(p): return torch.from_numpy(np.asarray(Image.open(p).convert("RGB"), np.float32) / 255).permute(2, 0, 1)[None].cuda()
OUT = []
for a in sorted(glob.glob(str(D / "* After.png")), key=lambda f: int(re.search(r"_(\d+) After", f).group(1))):
    n = int(re.search(r"_(\d+) After", a).group(1))
    x, y = load(a.replace(" After", " Before")), load(a)
    if float(x.mean()) < 0.02: continue
    ctl = cr.Controls(**next(v for k, v in S.items() if n in k))
    d = (y - x)[:, :, 16:]
    res = []; rec = {'pair': n}
    for sp in (1, 3):
        o = (torch.round(cr.spatial(x, ctl, False, sp) * 255) / 255 - x)[:, :, 16:]
        rec[f'space{sp}'] = {'mean_abs_err_codes': 255*float((o-d).abs().mean()), 'corr': float((o*d).sum()/(o.norm()*d.norm()+1e-9)), 'norm_ratio': float(o.norm()/(d.norm()+1e-9))}
        res.append(f"space{sp} err {255*float((o-d).abs().mean()):.3f} corr {float((o*d).sum()/(o.norm()*d.norm()+1e-9)):.3f} ratio {float(o.norm()/(d.norm()+1e-9)):.2f}")
    rec['game_mean_abs_delta_codes'] = 255 * float(d.abs().mean()); OUT.append(rec)
    print(n, ctl.preset, ctl.strength, "|game d| %.3f" % (255 * float(d.abs().mean())), " | ".join(res))
(Path(__file__).parent / "research" / "claude_p11_ingame_repro.json").write_text(json.dumps(OUT, indent=1))
