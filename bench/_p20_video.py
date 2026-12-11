"""P20 video-metric line (research/P20_RESEARCH.md H1): ColorVideoVDP JOD and CGVQM-5 of frames 12-29 vs the 1080p
reference per series at matched g_mid 1.15 / 1.25 (Strength interpolated from the _p20_temporal.py grid file). History
from TAAU frame 0 at 60 fps (as _th_video.py). Series: P19 (pixel path), P19 T, and P20_VARIANTS (as _p20_temporal.py).
usage: python _p20_video.py out.json grid.json still|moving   (resumes)"""
import json, sys
from pathlib import Path
import torch
import _p18_temporal as pt
import video_metrics as vm
from _p20_temporal import series
from _th_video import s_at, FIRST_V, TARGETS
from qrisp_train_data import SPLITS, LAST, _paths, _png
from _p17m3_engine_mv import taau_frames, DEV


@torch.inference_mode()
def main(out, gridf, kind):
    grid = json.load(open(gridf))
    if kind == "still": segs = list(grid)
    else:
        by = {}
        for k in grid: by.setdefault(k.split("/")[0], []).append(k)
        segs = [v[i] for v in by.values() for i in sorted({0, len(v) // 2})]
    cals = {}
    for split, (scenes, calf) in SPLITS.items():
        c = json.load(open(Path(__file__).parent / "research" / calf)); cals.update({s: c[s] for s in scenes})
    res = json.load(open(out)) if Path(out).exists() else {}
    pt.FIRST = FIRST_V
    SER = series(None)
    for key in segs:
        if key in res: continue
        scene, seg = key.split("/")
        fr = taau_frames(scene, seg, cals[scene], LAST + 1)
        ts = list(range(FIRST_V, LAST + 1))
        ref = torch.stack([_png(_paths(scene, seg, t)["ref"]).to(DEV) for t in ts])
        inp = torch.stack([fr[t] for t in ts])
        r = {"input": {"jod": vm.cvvdp_jod(inp, ref), "cgvqm5": vm.cgvqm_q(inp, ref, 5)}}
        for name, spec in SER.items():
            for t in TARGETS:
                S = s_at(grid[key]["rows"], name, t)
                if S is None: continue
                ys = pt.run(spec, fr, S); y = torch.stack([ys[u] for u in ts])
                r[f"{name} {t}"] = {"S": S, "jod": vm.cvvdp_jod(y, ref), "cgvqm5": vm.cgvqm_q(y, ref, 5)}
        res[key] = r
        print(key, " ".join(f"{n}: {v['jod']:.4f}/{v['cgvqm5']:.2f}" for n, v in r.items()), flush=True)
        json.dump(res, open(out, "w"), indent=0)


if __name__ == "__main__":
    main(*sys.argv[1:4])
