"""P18 criterion 4, video metrics (research/P18_RESEARCH.md): ColorVideoVDP JOD and CGVQM-5 on frames 12-29 of the QRISP
TAAU segments of _p18_temporal.py, per series at matched g_mid 1.15 / 1.25 (Strength interpolated from that run's grid).
Series: P17 spatial, P17 T, P18 T and the variant from the P18_VARIANT run (rows merged by _p18_summary.load).
usage: python _p18_video.py out.json still|moving main.json variant.json [p18.fx] [variant.fx]   (resumes)"""
import json, sys
from pathlib import Path
import torch
import video_metrics as vm
import _p18_temporal as pt
from _p18_summary import load
from _th_video import s_at
from qrisp_train_data import SPLITS, LAST, _paths, _png
from _p17m3_engine_mv import taau_frames, DEV

FIRST_V, TARGETS = 12, (1.15, 1.25)
ROOT = Path(__file__).resolve().parent


def main(out, kind, main_json, variant_json, p18=ROOT / "experimental" / "AcuityP18.fx", variant=ROOT / "experimental" / "AcuityP18w.fx"):
    p18, variant = Path(p18).resolve(), Path(variant).resolve()
    grid = load(main_json, variant_json)
    series = {"P17": (pt.P17, False, False, 0.65), "P17 T": (pt.P17, True, True, 0.65), "P18 T": (p18, True, True, 0.65),
              f"{variant.stem} T": (variant, True, True, 0.65)}
    cals = {}
    for split, (scenes, calf) in SPLITS.items():
        c = json.load(open(ROOT / "research" / calf)); cals.update({s: c[s] for s in scenes})
    res = json.load(open(out)) if Path(out).exists() else {}
    pt.FIRST = FIRST_V  # run() returns frames from FIRST_V on (history from frame 0)
    import os
    stride = int(os.environ.get("P18_VIDEO_STRIDE", "1"))  # moving: 3 -> 4 of the 12 segments (run time)
    for key in list(grid)[::stride]:
        if key in res: continue
        scene, seg = key.split("/")
        fr = taau_frames(scene, seg, cals[scene], LAST + 1)
        ts = list(range(FIRST_V, LAST + 1))
        ref = torch.stack([_png(_paths(scene, seg, t)["ref"]).to(DEV) for t in ts])
        r = {"input": {"jod": vm.cvvdp_jod(torch.stack([fr[t] for t in ts]), ref), "cgvqm5": vm.cgvqm_q(torch.stack([fr[t] for t in ts]), ref, 5)}}
        for name, spec in series.items():
            for t in TARGETS:
                S = s_at(grid[key]["rows"], name, t)
                if S is None: continue
                ys = pt.run(spec, fr, S); y = torch.stack([ys[u] for u in ts])
                r[f"{name} {t}"] = {"S": S, "jod": vm.cvvdp_jod(y, ref), "cgvqm5": vm.cgvqm_q(y, ref, 5)}
        res[key] = r
        print(key, " ".join(f"{n}: {v['jod']:.4f}/{v['cgvqm5']:.2f}" for n, v in r.items()), flush=True)
        json.dump(res, open(out, "w"), indent=0)


if __name__ == "__main__":
    main(*sys.argv[1:])
