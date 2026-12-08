"""Static-camera segment scan (framework v2 temporal calibration follow-up; research/P17_RESEARCH.md).
Per QRISP training segment: 99th percentile of engine motion magnitude (1080p px) over frames 22-29 (max over frames).
No sharpener is run. usage: python _v2_static_scan.py -> research/claude_v2_static_scan.json"""
import json
from pathlib import Path
import torch
import qrisp_train_data as qt
from qrisp_train_data import SPLITS, LAST
from _p17m3_engine_mv import mv_hr

FIRST = 22


def main():
    res = {}
    for split in ("qrisp_train", "qrisp_train2"):
        scenes, calf = SPLITS[split]
        cal = json.load(open(Path(__file__).parent / "research" / calf))
        dup = qt.duplicates(split) if split != "qrisp_train" else {}
        for scene in scenes:
            for seg in qt.segments(scene):
                if seg in dup.get(scene, {}): continue
                p99 = 0.0
                for t in range(FIRST, LAST + 1):
                    my, mx = mv_hr(scene, seg, t, cal[scene], 1080, 1920)
                    p99 = max(p99, float(torch.quantile((mx * mx + my * my).sqrt().flatten()[::97], 0.99)))
                res.setdefault(scene, {})[seg] = p99
            st = [s for s, v in res[scene].items() if v < 0.05]
            print(scene, f"{len(res[scene])} segs, static(<0.05px) {len(st)}", flush=True)
    json.dump(res, open(Path(__file__).parent / "research" / "claude_v2_static_scan.json", "w"), indent=0)


if __name__ == "__main__":
    main()
