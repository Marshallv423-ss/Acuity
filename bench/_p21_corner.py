"""P21 G3 probe: corners and junctions. Supersampled (8x) polygons on a 512x512 canvas: rotated squares (90 deg corners),
thin wedges (30 / 45 deg), T and X junctions of bars, random rotations and contrasts (seeded). Reference = the
anti-aliased render, input = reference (x) Gaussian sigma (default 0.8). Real shaders (pixel path, gpurun). Per class:
luma RMSE vs reference within 3 px of a corner / junction point and on straight edges >= 6 px from any vertex, and the
error ratio corner / edge. usage: python _p21_corner.py out.json name=shader.fx [name=shader.fx ...]"""
import json, math, random, sys
import numpy as np, torch
from pathlib import Path
from PIL import Image, ImageDraw
from acuity_gpu import draw
from candidate_ref import Controls
from _p21_dof import gblur, luma

N, SS = 512, 8


def scene(seed):
    rng = random.Random(seed)
    img = Image.new("L", (N * SS, N * SS), 0); d = ImageDraw.Draw(img)
    bg = rng.uniform(0.2, 0.4); d.rectangle([0, 0, N * SS, N * SS], fill=int(bg * 255))
    corners, edges = [], []
    for k in range(16):
        cx, cy = 64 + (k % 4) * 128, 64 + (k // 4) * 128
        a = rng.uniform(0, math.pi); val = int(rng.uniform(0.55, 0.85) * 255); kind = k % 4
        if kind == 0:  # square, 90 deg corners
            r = 34; pts = [(cx + r * math.cos(a + j * math.pi / 2), cy + r * math.sin(a + j * math.pi / 2)) for j in range(4)]
            d.polygon([(x * SS, y * SS) for x, y in pts], fill=val); corners += pts; edges += [(pts[j], pts[(j + 1) % 4]) for j in range(4)]
        elif kind in (1, 2):  # wedge, 30 or 45 deg apex
            ap = math.radians(30 if kind == 1 else 45); L = 48
            p0 = (cx - 0.5 * L * math.cos(a), cy - 0.5 * L * math.sin(a))
            p1 = (p0[0] + L * math.cos(a - ap / 2), p0[1] + L * math.sin(a - ap / 2)); p2 = (p0[0] + L * math.cos(a + ap / 2), p0[1] + L * math.sin(a + ap / 2))
            d.polygon([(x * SS, y * SS) for x, y in (p0, p1, p2)], fill=val); corners.append(p0); edges += [(p0, p1), (p0, p2)]
        else:  # X junction of two 6 px bars (alternating with a T)
            w = 3.0
            for b, half in ((a, 44), (a + math.pi / 2 + rng.uniform(-0.3, 0.3), 44 if seed % 2 else 0)):
                ux, uy = math.cos(b), math.sin(b); vx, vy = -uy, ux
                s0 = -44 if half else 0
                pts = [(cx + s0 * ux + w * vx, cy + s0 * uy + w * vy), (cx + 44 * ux + w * vx, cy + 44 * uy + w * vy),
                       (cx + 44 * ux - w * vx, cy + 44 * uy - w * vy), (cx + s0 * ux - w * vx, cy + s0 * uy - w * vy)]
                d.polygon([(x * SS, y * SS) for x, y in pts], fill=val)
            corners.append((cx, cy))
    ref = np.asarray(img.resize((N, N), Image.BOX), dtype=np.float32) / 255
    return ref, corners, edges


def masks(corners, edges):
    yy, xx = np.mgrid[0:N, 0:N] + 0.5
    near = np.zeros((N, N), bool)
    for x, y in corners: near |= (xx - x) ** 2 + (yy - y) ** 2 <= 9
    far = np.ones((N, N), bool)
    for x, y in corners: far &= (xx - x) ** 2 + (yy - y) ** 2 >= 36
    edge = np.zeros((N, N), bool)
    for (x0, y0), (x1, y1) in edges:
        dx, dy = x1 - x0, y1 - y0; L2 = dx * dx + dy * dy
        t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / L2, 0, 1)
        edge |= (xx - x0 - t * dx) ** 2 + (yy - y0 - t * dy) ** 2 <= 4
    return near, edge & far


def main(out, specs, sigma=0.8):
    res = {}
    for seed in range(4):
        ref, corners, edges = scene(seed); near, edge = masks(corners, edges)
        r = torch.from_numpy(ref).cuda()[None, None].repeat(1, 3, 1, 1); x = gblur(r, sigma)
        for name, sh in [("input", None)] + [s.split("=", 1) for s in specs]:
            for S in ((0.0,) if sh is None else (0.8, 1.6, 2.4)):
                y = x if sh is None else draw(x[0], Controls(strength=S), compute=False, shader=Path(sh).resolve())[:3][None].clamp(0, 1)
                e = ((luma(y) - luma(r))[0] * 255).cpu().numpy()
                rec = res.setdefault(f"{name} S{S}", {"corner": [], "edge": []})
                rec["corner"].append(float(np.sqrt((e[near] ** 2).mean()))); rec["edge"].append(float(np.sqrt((e[edge] ** 2).mean())))
    for k, v in res.items():
        c, e = np.mean(v["corner"]), np.mean(v["edge"]); print(f"{k:16s} corner {c:6.3f} edge {e:6.3f} ratio {c / e:5.3f}")
    Path(out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
