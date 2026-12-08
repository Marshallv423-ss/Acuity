"""P19 H1, H2, H3, H5, H9 (research/P19_RESEARCH.md): synthetic temporal events built from the real 8-bit frames of
_equiv_gpu (FH6 FSR 4, Dawnwalker DLSS), rendered as sequences of N frames through gpurun (history from frame 0).
Events:
  pan_q / pan1 / pan2 / pan4 : whole-frame pan at 0.25 / 1 / 2 / 4 px per frame (bilinear, quantized to 8 bit)
  rotate     : a straight high-contrast edge rotating in place by 1.5 degrees per frame inside a disc
  diag_line  : a thin bright line moving diagonally (1 px right + 1 px down per frame) over the frame
  disocc     : an opaque textured occluder moving 3 px per frame
  soft_step  : the frame blurred (Gaussian sigma 1.2) for the first half, sharp for the second (regional softness step)
  exposure   : global exposure ramp, luma x (1 + 0.01 t)
  noise      : static frame + independent Gaussian noise (sigma 2 codes, per channel) per frame
  curve_drift: a dark disc on the frame drifting 0.2 px per frame (curved edges, shock side near the inflection)
Trail = |temporal - own spatial| (codes, max over RGB) on the pixels the event changed within the last 4 frames
(pans, exposure, noise: every pixel) over the frames after warm-up; flicker = RMS of frame-to-frame output change on
pixels the event did not change (static content), relative to the input's (noise event: amplification of the noise).
Colour flicker: the same on the colour differences RGB - mean(RGB).
usage: python _p19_synth.py out.json name=shader.fx[:define=val,...] ...   (resumes)"""
import json, math, sys
from pathlib import Path
import numpy as np, torch
import torch.nn.functional as F
import _p19 as q

N, W0 = 20, 6


def q8(x):
    return (x.clamp(0, 1) * 255).round() / 255


def shift(a, dx, dy):
    _, h, w = a.shape
    gy, gx = torch.meshgrid(torch.linspace(-1, 1, h), torch.linspace(-1, 1, w), indexing="ij")
    g = torch.stack((gx + 2 * dx / (w - 1), gy + 2 * dy / (h - 1)), -1)[None]
    return F.grid_sample(a[None], g, mode="bilinear", padding_mode="border", align_corners=True)[0]


def blur(a, s):
    r = int(3 * s + 1); k = torch.exp(-torch.arange(-r, r + 1).float() ** 2 / (2 * s * s)); k /= k.sum()
    x = F.conv2d(F.pad(a[:, None], (r, r, 0, 0), mode="replicate"), k.view(1, 1, 1, -1))
    return F.conv2d(F.pad(x, (0, 0, r, r), mode="replicate"), k.view(1, 1, -1, 1))[:, 0]


def events(a, b, seed=0):
    """-> name: (frames [N,3,h,w], changed(t) -> bool[h,w] or None for 'all pixels')"""
    _, h, w = a.shape
    yy, xx = torch.meshgrid(torch.arange(h).float(), torch.arange(w).float(), indexing="ij")
    ev = {}
    for name, v in (("pan_q", 0.25), ("pan1", 1.0), ("pan2", 2.0), ("pan4", 4.0)):
        ev[name] = (q8(torch.stack([shift(a, v * t, 0.0) for t in range(N)])), None)
    cy, cx, R = h / 2, w / 2, min(h, w) / 4
    disc = ((yy - cy) ** 2 + (xx - cx) ** 2) < R * R
    fr, masks = [], []
    for t in range(N):
        th = math.radians(20 + 1.5 * t)
        side = ((xx - cx) * math.cos(th) + (yy - cy) * math.sin(th)) > 0
        f = a.clone(); edge = torch.where(side, 0.85, 0.15)
        f[:, disc] = edge[disc]; fr.append(f); masks.append(disc.clone())
    ev["rotate"] = (q8(torch.stack(fr)), lambda t, m=masks: m[t].numpy())
    fr, cover = [], []
    for t in range(N):
        line = (yy - (h * 0.2 + t)).abs() < 0.75  # horizontal line moving down 1 px/frame ...
        line &= (xx > w * 0.1 + t) & (xx < w * 0.9)  # ... and its start moving right: diagonal motion of the end
        f = a.clone(); f[:, line] = 0.95; fr.append(f); cover.append(line)
    ev["diag_line"] = (q8(torch.stack(fr)), lambda t, c=cover: (torch.stack(c[max(0, t - 4):t + 1]).any(0)).numpy())
    occ = b[:, :h // 3, :w // 4]; fr, cover = [], []
    for t in range(N):
        f = a.clone(); x0, y0 = 4 + 3 * t, h // 3
        f[:, y0:y0 + occ.shape[1], x0:x0 + occ.shape[2]] = occ; fr.append(f)
        m = torch.zeros(h, w, dtype=torch.bool); m[y0:y0 + occ.shape[1], x0:x0 + occ.shape[2]] = True; cover.append(m)
    ev["disocc"] = (torch.stack(fr), lambda t, c=cover: (torch.stack(c[max(0, t - 4):t]).any(0) & ~c[t]).numpy() if t > 0 else c[0].numpy() & False)
    soft = q8(blur(a, 1.2))
    ev["soft_step"] = (torch.stack([soft if t < N // 2 else a for t in range(N)]), lambda t: np.ones((h, w), bool) if N // 2 <= t < N // 2 + 5 else np.zeros((h, w), bool))
    ev["exposure"] = (q8(torch.stack([a * (1 + 0.01 * t) for t in range(N)])), None)
    g = torch.Generator().manual_seed(seed)
    ev["noise"] = (q8(torch.stack([a + torch.randn(a.shape, generator=g) * (2 / 255) for t in range(N)])), None)
    r2 = min(h, w) / 6; fr = []
    for t in range(N):
        d = ((yy - h / 2) ** 2 + (xx - (w / 2 + 0.2 * t)) ** 2).sqrt()
        cov = (r2 + 0.5 - d).clamp(0, 1)  # anti-aliased disc
        fr.append(a * (1 - cov) + 0.1 * cov)
    ev["curve_drift"] = (q8(torch.stack(fr)), lambda t: (((yy - h / 2) ** 2 + (xx - w / 2) ** 2).sqrt() - r2).abs().numpy() < 4)
    return ev


def cdiff(x):
    return x - x.mean(-1, keepdims=True)


def measure(x, tmp, spa, changed):
    n, h, w, _ = tmp.shape
    xi = x.permute(0, 2, 3, 1).numpy()
    d = np.abs(tmp - spa).max(-1) * 255
    ts = range(W0, n)
    if changed is None: vals = np.concatenate([d[t].ravel() for t in ts])
    else: vals = np.concatenate([d[t][changed(t)] for t in ts if changed(t).any()] or [np.zeros(1)])
    static = [~changed(t) & ~changed(t - 1) for t in ts] if changed is not None else [np.ones((h, w), bool) for t in ts]
    fl = lambda y: math.sqrt(np.mean(np.concatenate([((y[t] - y[t - 1]) ** 2)[m].ravel() for t, m in zip(ts, static)])) + 1e-20)
    lu = lambda y: y @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    lfl = lambda y: math.sqrt(np.mean(np.concatenate([((lu(y[t]) - lu(y[t - 1])) ** 2)[m].ravel() for t, m in zip(ts, static)])) + 1e-20)
    return {"trail_mean": float(vals.mean()), "trail_p99": float(np.percentile(vals, 99)), "trail_max": float(vals.max()),
            "luma_flicker_rel_input": lfl(tmp) / lfl(xi), "luma_flicker_rel_spatial": lfl(tmp) / lfl(spa),
            "colour_flicker_rel_input": fl(cdiff(tmp)) / fl(cdiff(xi)), "colour_flicker_rel_spatial": fl(cdiff(tmp)) / fl(cdiff(spa))}


def parse(arg):
    name, spec = arg.split("=", 1)
    path, _, defs = spec.partition(":")
    sh = Path(path).resolve()
    if defs:
        kw = dict(kv.split("=") for kv in defs.split(","))
        sh = q.variant(**kw) if Path(path).resolve() == q.P19X.resolve() else sh
    return name, sh


def main(out, specs):
    shaders = dict(parse(s) for s in specs)
    fr = q.frames8()
    pairs = {"fh6": (fr[0], fr[1]), "dawnwalker": (fr[3][:, :480, :640], fr[4][:, :480, :640])}
    res = json.load(open(out)) if Path(out).exists() else {}
    for pname, (a, b) in pairs.items():
        for ename, (x, changed) in events(a, b).items():
            for S in (0.8, 2.0):
                key = f"{pname} {ename} S{S}"
                row = res.get(key, {})
                for sname, sh in shaders.items():
                    if sname in row: continue
                    tmp, spa = q.run(x, sh, "t", S), q.run(x, sh, "cs", S)
                    row[sname] = measure(x, tmp, spa, changed)
                res[key] = row
                print(key, " | ".join(f"{k}: trail {v['trail_mean']:.3f}/{v['trail_p99']:.2f} fl {v['luma_flicker_rel_spatial']:.3f} cfl {v['colour_flicker_rel_spatial']:.3f}"
                                      for k, v in row.items()), flush=True)
                json.dump(res, open(out, "w"), indent=0)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
