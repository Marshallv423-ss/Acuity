"""Cycle TH video-metric line (pre-registered in research/P17_RESEARCH.md): ColorVideoVDP JOD and CGVQM-5 per series
at matched g_mid. usage: python _th_video.py out.json still|moving   (resumes)"""
import json, sys
from pathlib import Path
import numpy as np, torch
import _th_eval as th
import video_metrics as vm
from qrisp_train_data import SPLITS, LAST, _paths, _png
from _p17m3_engine_mv import taau_frames, DEV

FIRST_V, TARGETS = 12, (1.15, 1.25)


def s_at(rows, series, t):
    rr = sorted([(v["g_mid"], float(n.rsplit(" S", 1)[1])) for n, v in rows.items() if n.rsplit(" S", 1)[0] == series])
    g = [a for a, _ in rr]
    return float(np.interp(t, g, [b for _, b in rr])) if g[0] <= t <= g[-1] else None


def main(out, kind):
    grid = json.load(open(Path(__file__).parent / "research" / f"claude_th_{kind}.json"))
    if kind == "still": segs = list(grid)
    else:
        by = {}
        for k in grid: by.setdefault(k.split("/")[0], []).append(k)
        segs = [v[i] for v in by.values() for i in sorted({0, len(v) // 2})]
    cals = {}
    for split, (scenes, calf) in SPLITS.items():
        c = json.load(open(Path(__file__).parent / "research" / calf)); cals.update({s: c[s] for s in scenes})
    res = json.load(open(out)) if Path(out).exists() else {}
    th.START, th.FIRST = 0, FIRST_V
    for key in segs:
        if key in res: continue
        scene, seg = key.split("/")
        fr = taau_frames(scene, seg, cals[scene], LAST + 1)
        ts = list(range(FIRST_V, LAST + 1))
        ref = torch.stack([_png(_paths(scene, seg, t)["ref"]).to(DEV) for t in ts])
        inp = torch.stack([fr[t] for t in ts])
        r = {"input": {"jod": vm.cvvdp_jod(inp, ref), "cgvqm5": vm.cgvqm_q(inp, ref, 5)}}
        for s in th.SERIES:
            for t in TARGETS:
                S = s_at(grid[key]["rows"], s, t)
                if S is None: continue
                ys = th.run(s, fr, S); y = torch.stack([ys[u] for u in ts])
                r[f"{s} {t}"] = {"S": S, "jod": vm.cvvdp_jod(y, ref), "cgvqm5": vm.cgvqm_q(y, ref, 5)}
        res[key] = r
        print(key, " ".join(f"{n}: {v['jod']:.4f}/{v['cgvqm5']:.2f}" for n, v in r.items()), flush=True)
        json.dump(res, open(out, "w"), indent=0)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
