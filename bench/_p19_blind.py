"""P19 H2 (rejection blind spots): the history match compares 13 luma samples (centre, 1 px and 2 px crosses), while the
structure tensor (coherence, orientation), the shock-side curvature (binomial 3x3 blur, then second derivative), the
slope-overlap confidence (21 texels) and the tangent taps (+-3 px) read further. Sparse 1 px sparkles (+-40 codes, new
random positions every frame, density 1/150) over real 8-bit frames change those inputs without touching the matched
samples of most nearby pixels. For pixels whose 13 matched samples did not change between t-1 and t but whose 7x7
neighbourhood did, grouped by the nearest changed offset (d1 = (1,1), kn = (1,2), d2 = (2,2), x3 = (0,3), r3 = other
3-ring), reports:
  spatial_change: |spatial_t - spatial_{t-1}| (how much the correction should have changed), codes
  error: |temporal_t - spatial_t| (what history kept of the old correction), codes; mean / p99
  kept: error / spatial_change (mean ratio; 0 = followed, 1 = stuck on the previous correction)
usage: python _p19_blind.py out.json name=shader.fx[:DEF=val,...] ..."""
import json, sys
import numpy as np, torch
import torch.nn.functional as F
import _p19 as q
from _p19_synth import parse, q8

N, W0 = 16, 4
CLASSES = {"d1": [(1, 1)], "kn": [(1, 2), (2, 1)], "d2": [(2, 2)], "x3": [(0, 3), (3, 0)], "r3": [(1, 3), (3, 1), (2, 3), (3, 2), (3, 3)]}
MATCH = [(0, 0), (0, 1), (1, 0), (0, 2), (2, 0)]


def sym(offs):
    return {(sy * dy, sx * dx) for dy, dx in offs for sy in (-1, 1) for sx in (-1, 1)} | {(sx * dx, sy * dy) for dy, dx in offs for sy in (-1, 1) for sx in (-1, 1)}


def hit(mask, offs):
    """pixels p with mask[p + o] for some o in offs (mask: bool [h, w])."""
    m = torch.from_numpy(mask).float()[None, None]
    k = torch.zeros(1, 1, 7, 7)
    for dy, dx in offs: k[0, 0, 3 + dy, 3 + dx] = 1
    return (F.conv2d(F.pad(m, (3, 3, 3, 3)), k.flip(-1, -2)) > 0)[0, 0].numpy()


def sequence(a, seed=0):
    _, h, w = a.shape
    g = torch.Generator().manual_seed(seed)
    fr, dots = [], []
    for t in range(N):
        d = torch.rand(h, w, generator=g) < 1 / 150
        sign = torch.where(torch.rand(h, w, generator=g) < 0.5, -1.0, 1.0)
        fr.append((a + (d * sign * 40 / 255)[None]).clamp(0, 1)); dots.append(d.numpy())
    return q8(torch.stack(fr))


def main(out, specs):
    shaders = dict(parse(s) for s in specs)
    fr = q.frames8()
    bases = {"fh6": fr[0], "dawnwalker": fr[3][:, :480, :640]}
    res = {}
    for bname, a in bases.items():
        x = sequence(a)
        xi = x.permute(0, 2, 3, 1).numpy()
        changed = [np.zeros(xi.shape[1:3], bool)] + [np.abs(xi[t] - xi[t - 1]).max(-1) > 0 for t in range(1, N)]
        groups = {}
        for t in range(W0, N):
            free = ~hit(changed[t], sym(MATCH))
            seen = np.zeros_like(free)
            for c, offs in CLASSES.items():
                m = free & hit(changed[t], sym(offs)) & ~seen
                seen |= m
                groups.setdefault(c, []).append(m)
            groups.setdefault("none", []).append(free & ~seen)  # nothing changed within 3 px: steady-state reference
        for S in (0.8, 2.0):
            row = {}
            for name, sh in shaders.items():
                tmp, spa = q.run(x, sh, "t", S), q.run(x, sh, "cs", S)
                r = {}
                for c, ms in groups.items():
                    ch = np.concatenate([np.abs(spa[t] - spa[t - 1]).max(-1)[m] for t, m in zip(range(W0, N), ms)]) * 255
                    er = np.concatenate([np.abs(tmp[t] - spa[t]).max(-1)[m] for t, m in zip(range(W0, N), ms)]) * 255
                    big = ch > 0.5
                    r[c] = {"n": int(ch.size), "spatial_change_mean": float(ch.mean()), "error_mean": float(er.mean()),
                            "error_p99": float(np.percentile(er, 99)), "kept_where_change_gt_half_code": float((er[big] / ch[big]).mean()) if big.any() else 0.0}
                row[name] = r
            res[f"{bname} S{S}"] = row
            print(f"{bname} S{S}", " || ".join(f"{n}: " + " ".join(f"{c} {v['error_mean']:.3f}/{v['error_p99']:.2f}/{v['kept_where_change_gt_half_code']:.2f}" for c, v in r.items()) for n, r in row.items()), flush=True)
            json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
