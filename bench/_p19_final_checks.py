"""P19 final-file checks for the last two open items.
noise: rejection sensitivity to the regional noise estimate. From frame 6 on, per-frame Gaussian noise (sigma 3 codes) is
  added to alternate 16x16 tiles of an 8-bit frame; the other tiles stay bit-identical, so the matched samples of their
  interior pixels (> 3 px from any noisy tile) never change while the regional noise floor (block statistics) rises.
  On those interior pixels, frames 6..15: spatial_change = |spatial_t - spatial_5| (how much the correction should move),
  error = |temporal_t - spatial_t| (what history kept), in codes; first 4 frames after the step and the rest.
fp16: h6 on the final production file (fp16 history and correction): temporal on a static sequence vs compute, and the
  compute output vs the pixel path, for the ramp images of _p19_spatial.h6 in SDR / scRGB / PQ / HLG.
usage: python _p19_final_checks.py out.json name=shader.fx ..."""
import json, sys
from pathlib import Path
import numpy as np, torch
import torch.nn.functional as F
import _p19 as q
from _p19_spatial import ramps, to_space, perceptual, stat
from _p19_synth import parse, q8

N, STEP = 16, 6


def noise_sequence(a, seed=0):
    _, h, w = a.shape
    yy, xx = np.mgrid[0:h, 0:w]
    noisy = ((yy // 16 + xx // 16) % 2 == 1)
    g = torch.Generator().manual_seed(seed)
    fr = []
    for t in range(N):
        n = torch.randn(1, h, w, generator=g) * 3 / 255 if t >= STEP else torch.zeros(1, h, w)
        fr.append((a + n * torch.from_numpy(noisy)[None]).clamp(0, 1))
    m = torch.from_numpy(noisy).float()[None, None]
    near = (F.max_pool2d(F.pad(m, (3, 3, 3, 3), mode="replicate"), 7, stride=1) > 0)[0, 0].numpy()
    return q8(torch.stack(fr)), ~near


def noise(shaders):
    fr = q.frames8()
    res = {}
    for bname, a in {"fh6": fr[0], "dawnwalker": fr[3][:, :480, :640]}.items():
        x, clean = noise_sequence(a)
        for S in (0.8, 2.0):
            row = {}
            for name, sh in shaders.items():
                tmp, spa = q.run(x, sh, "t", S), q.run(x, sh, "cs", S)
                r = {}
                for part, ts in (("first4", range(STEP, STEP + 4)), ("rest", range(STEP + 4, N))):
                    ch = np.concatenate([np.abs(spa[t] - spa[STEP - 1]).max(-1)[clean] for t in ts]) * 255
                    er = np.concatenate([np.abs(tmp[t] - spa[t]).max(-1)[clean] for t in ts]) * 255
                    r[part] = {"spatial_change_mean": float(ch.mean()), "spatial_change_p99": float(np.percentile(ch, 99)),
                               "error_mean": float(er.mean()), "error_p99": float(np.percentile(er, 99))}
                r["pixels"] = int(clean.sum())
                row[name] = r
            res[f"{bname} S{S}"] = row
            print(f"noise {bname} S{S}", " || ".join(f"{n}: " + " ".join(f"{p} ch {v[p]['spatial_change_mean']:.3f}/{v[p]['spatial_change_p99']:.2f} err {v[p]['error_mean']:.3f}/{v[p]['error_p99']:.2f}" for p in ("first4", "rest")) for n, v in row.items()), flush=True)
    return res


def fp16(shader):
    out = {}
    x0 = ramps()
    for space in (1, 2, 3, 4):
        x = to_space(x0 * 0.9 if space == 2 else x0, space)
        for S in (0.8, 2.0):
            cs = perceptual(q.run(x, shader, "cs", S, space=space), space)
            ps = perceptual(q.run(x, shader, "ps", S, space=space), space)
            t = perceptual(q.run(x[1:].expand(8, -1, -1, -1).contiguous(), shader, "t", S, space=space), space)
            row = {"temporal_static_vs_cs": stat(255 * (t[-1] - cs[1])), "cs_vs_ps_pure": stat(255 * (cs[0] - ps[0])),
                   "cs_vs_ps_textured": stat(255 * (cs[1] - ps[1]))}
            out[f"space{space} S{S}"] = row
            print(f"fp16 space{space} S{S}", json.dumps({k: v["max"] for k, v in row.items()}), flush=True)
    return out


def main(out, specs):
    shaders = dict(parse(s) for s in specs)
    final = next(iter(shaders.values()))
    res = {"noise": noise(shaders), "fp16_final": fp16(final)}
    json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
