import torch, torch.nn.functional as F
from common import *
sets = make_sets()
def classes(R):
    cl = {}
    for dy in range(-R, R+1):
        for dx in range(-R, R+1):
            k = tuple(sorted((abs(dx), abs(dy))))
            cl.setdefault(k, []).append((dx, dy))
    return cl
def feats(Y, R):
    H, W = Y.shape[2], Y.shape[3]
    Yp = F.pad(Y, (R,R,R,R), mode='replicate')
    cl = classes(R); keys = sorted(cl)
    fs = [sum(Yp[:, :, R+dy:R+dy+H, R+dx:R+dx+W] for dx, dy in cl[k]) for k in keys]
    return keys, torch.stack([f.flatten() for f in fs], 1)
def fit(deg, gt, R):
    Y, G = (deg*LUMA).sum(1, keepdim=True), (gt*LUMA).sum(1, keepdim=True)
    keys, A = feats(Y, R)
    b = G.flatten()
    w = torch.linalg.lstsq(A.double().cpu(), b.double().cpu().unsqueeze(1)).solution.squeeze().float().to(DEV)
    return keys, w
def apply(x, keys, w, R):
    Y = (x*LUMA).sum(1, keepdim=True)
    _, A = feats(Y, R)
    Yn = (A @ w).view_as(Y)
    return (x + (Yn - Y)).clamp(0, 1)
for name in ['blur0.6', 'blur0.9', 'up67_bilin', 'up50_bicub', 'blur0.7_noise']:
    deg, gt = sets[name]
    out = []
    for R in (1, 2, 3):
        keys, w = fit(deg, gt, R)
        y = q8(apply(deg, keys, w, R))
        out.append(f"R{R}: lp {lpips_score(y, gt):.4f}")
        if R == 2: print(name, 'w5x5:', ' '.join(f"{k}:{v:+.4f}" for k, v in zip(keys, (w / torch.tensor([len(classes(2)[k]) for k in keys], device=DEV)*torch.tensor([len(classes(2)[k]) for k in keys], device=DEV)).tolist())))
    print(name, ' | '.join(out))
