"""P18 criterion 5 (research/P18_RESEARCH.md): ghosting and rejection on synthetic sequences built from real 8-bit frames
(_equiv_gpu.frames). Events: scene cut (frame A then frame B), disocclusion (an opaque textured occluder moving 3 px per
frame over a static background) and a subpixel pan (0.25 px per frame, bilinear). Trail = |temporal - own spatial|
(P17 T: P17 with ACUITY_TEMPORAL=1 against P17 compute, P18 T against P18 compute), in 8-bit codes:
cut: frames 0-4 after the cut; disocclusion: pixels the occluder covered within the last 4 frames; pan: all frames
after warm-up. Worst-frame crops go to research/claude_p18_ghost/.
usage: python _p18_ghost.py out.json [p18.fx [extra.fx ...]]"""
import json, sys, tempfile
from pathlib import Path
import numpy as np, torch
import torch.nn.functional as F
from acuity_gpu import args_for, program
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import run_checked, runner_env
from _equiv_gpu import frames
from _p18_consistency import RUNNER, P17
from _p18_temporal import words, MS

ROOT = Path(__file__).resolve().parent
N, CUT, W0 = 24, 12, 8  # frames, cut frame, warm-up


def seq(x, shader, temporal, S, stab=0.65):
    """x: [n,3,h,w] float; whole sequence in one gpurun launch. Returns [n,h,w,3] float (0-1)."""
    n, _, h, w = x.shape
    ps, opts = program(w, h, False, True, temporal, 1, shader, 1)
    ctl = Controls(strength=S, temporal=stab)
    with tempfile.TemporaryDirectory() as d:
        src, out, upd = Path(d) / "in.f32", Path(d) / "out.f32", Path(d) / "cb.bin"
        image_file(torch.cat((x, torch.ones_like(x[:, :1])), 1), src)
        upd.write_bytes(b"".join(words(args_for(ctl, temporal, frame=t, ms=MS)) for t in range(n)))
        opts.update(GPURUN_FLOAT_INPUT="1", GPURUN_FRAMES=str(n), GPURUN_CB_UPDATES=str(upd))
        run_checked([RUNNER, ps, src, w, h, out, *args_for(ctl, temporal, frame=0, ms=MS)], env=runner_env(opts))
        return np.fromfile(out, dtype="<f4").reshape(n, h, w, 4)[..., :3]


def q(x):
    return (x.clamp(0, 1) * 255).round() / 255


def events(a, b):
    """a, b: [3,h,w] (same size). Returns name -> (sequence [N,3,h,w], mask fn t -> bool[h,w] or None, frames)."""
    _, h, w = a.shape
    cut = torch.stack([a if t < CUT else b for t in range(N)])
    occ = b[:, :h // 3, :w // 4]  # textured occluder from another frame
    xs, y0 = [4 + 3 * t for t in range(N)], h // 3
    dis, cover = [], []
    for t in range(N):
        f = a.clone(); f[:, y0:y0 + occ.shape[1], xs[t]:xs[t] + occ.shape[2]] = occ; dis.append(f)
        m = torch.zeros(h, w, dtype=torch.bool); m[y0:y0 + occ.shape[1], xs[t]:xs[t] + occ.shape[2]] = True; cover.append(m)
    revealed = lambda t: (torch.stack(cover[max(0, t - 4):t]).any(0) & ~cover[t]).numpy()
    gy, gx = torch.meshgrid(torch.linspace(-1, 1, h), torch.linspace(-1, 1, w), indexing="ij")
    pan = []
    for t in range(N):
        g = torch.stack((gx + 2 * 0.25 * t / w, gy), -1)[None]
        pan.append(F.grid_sample(a[None], g, mode="bilinear", padding_mode="border", align_corners=True)[0])
    return {"cut": (cut, None, range(CUT, CUT + 5)), "disocclusion": (torch.stack(dis), revealed, range(W0, N)),
            "pan": (q(torch.stack(pan)), None, range(W0, N))}


def main(out, p18):
    fr = [(f.clamp(0, 1) * 255).round() / 255 for f in frames()]
    pairs = {"fh6": (fr[0], fr[1]), "dawnwalker": (fr[3], fr[4])}
    shaders_extra = {Path(x).stem: Path(x).resolve() for x in sys.argv[3:]}
    shaders = {"P17 T": P17, "P18 T": p18, **{f"{k} T": v for k, v in shaders_extra.items()}}
    crops = ROOT / "research" / "claude_p18_ghost"; crops.mkdir(exist_ok=True)
    res = {}
    for pname, (a, b) in pairs.items():
        for ename, (x, mask, ts) in events(a, b).items():
            for S in (0.8, 2.0):
                row = {}
                for sname, sh in shaders.items():
                    tmp, spa = seq(x, sh, True, S), seq(x, sh, False, S)
                    d = np.abs(tmp - spa).max(-1) * 255  # [N,h,w]
                    vals = np.concatenate([(d[t][mask(t)] if mask else d[t].ravel()) for t in ts])
                    worst = max(ts, key=lambda t: d[t][mask(t)].mean() if mask else d[t].mean())
                    row[sname] = {"mean": float(vals.mean()), "p99": float(np.percentile(vals, 99)), "max": float(vals.max()),
                                  "worst_frame": int(worst), "first_frame_mean": float((d[ts[0]][mask(ts[0])] if mask else d[ts[0]]).mean())}
                    if S == 2.0:
                        from PIL import Image
                        img = np.concatenate((tmp[worst], spa[worst], np.clip(np.abs(tmp[worst] - spa[worst]) * 8, 0, 1)), 1)
                        Image.fromarray((np.clip(img, 0, 1) * 255).round().astype(np.uint8)).resize(
                            (img.shape[1] // 2, img.shape[0] // 2)).save(crops / f"{pname}_{ename}_{sname.replace(' ', '')}.png")
                res[f"{pname} {ename} S{S}"] = row
                print(f"{pname} {ename} S{S}", " ".join(f"{k}: mean {v['mean']:.3f} p99 {v['p99']:.2f} max {v['max']:.1f} first {v['first_frame_mean']:.3f}"
                                                         for k, v in row.items()), flush=True)
    Path(out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "experimental" / "AcuityP18.fx").resolve())
