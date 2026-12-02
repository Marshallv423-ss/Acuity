"""W16: can a plateau cue pick out HUD edges without flagging scene edges? On the _w1_hud composite (dev backgrounds),
per 3x3 window with luma span >= T: flag if >= k texels lie within tol codes of the window max or min (flat overlay
colours). TP = flagged share of high-contrast HUD pixels; FP = flagged share of high-contrast pixels of the background
alone, and flagged share of all background pixels. usage: python _w16_cue.py"""
import numpy as np, torch
import torch.nn.functional as F
import candidate_ref as cr
from _w1_hud import hud_layer, backgrounds
from common import q8
torch.set_grad_enabled(False)

def cue(y, T, k, tol):
    p = F.pad(y[None, None], (1, 1, 1, 1), mode="replicate")
    nb = torch.stack([p[0, 0, 1 + dy:1 + dy + y.shape[0], 1 + dx:1 + dx + y.shape[1]] for dy in (-1, 0, 1) for dx in (-1, 0, 1)])
    hi, lo = nb.amax(0), nb.amin(0); span = hi - lo
    n = ((hi - nb) <= tol / 255).sum(0) + ((nb - lo) <= tol / 255).sum(0)
    return span >= T, (span >= T) & (n >= k)

rgb, alpha = hud_layer(480, 480)
hrgb = torch.from_numpy(rgb).permute(2, 0, 1)[None].cuda(); ha = torch.from_numpy(alpha)[None, None].cuda()
mask = F.max_pool2d((ha > 0.02).float(), 5, 1, 2)[0, 0] > 0
L = lambda t: cr.perceptual_luma(t, 1)[0, 0]
cfg = [(T, k, tol) for T in (0.15, 0.3) for k in (3, 4, 5, 6) for tol in (0, 1)]
acc = {c: [0, 0, 0, 0, 0] for c in cfg}
for key, bg in backgrounds():
    bg = q8(bg.cuda().clamp(0, 1)); comp = q8(bg * (1 - ha) + hrgb * ha)
    for c in cfg:
        hc, fl = cue(L(comp), *c); hb, fb = cue(L(bg), *c)
        a = acc[c]; a[0] += int((fl & mask).sum()); a[1] += int((hc & mask).sum())
        a[2] += int(fb.sum()); a[3] += int(hb.sum()); a[4] += fb.numel()
for c, a in acc.items():
    print(f"T {c[0]} k {c[1]} tol {c[2]}:  HUD TP {a[0] / max(a[1], 1):.3f}   scene FP (of high-contrast) {a[2] / max(a[3], 1):.4f}   scene flagged (of all) {a[2] / a[4]:.5f}")
