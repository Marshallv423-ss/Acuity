"""Calibration for the temporal line: temporal-error 'amplification' of the 1080p reference sequence itself relative to
the TAAU input (same scenes, segments, frames, motion vectors and mask as _v2_temporal.py). If the reference changes
more between frames than the input, part of a sharpener's amplification is genuine detail, not artefact.
usage: python _v2_temporal_ref.py"""
import json
from pathlib import Path
import numpy as np, torch
import qrisp_train_data as qt
from qrisp_train_data import SPLITS, GROUPS, LAST, _png, _paths
from _p17m3_engine_mv import taau_frames, sample, DEV
from _v2_temporal import grid, FIRST, NSEG, TOL
from methods import luma


@torch.inference_mode()
def main():
    res = {}
    for split in ("qrisp_train", "qrisp_train2"):
        scenes, calf = SPLITS[split]
        cal = json.load(open(Path(__file__).parent / "research" / calf))
        dup = qt.duplicates(split) if split != "qrisp_train" else {}
        for scene in scenes:
            if split != "qrisp_train":
                j = cal[scene]["jitter"]
                if not (0.35 <= abs(j["kx_phase"]) <= 0.75 and 0.35 <= abs(j["ky_phase"]) <= 0.75): continue
            segs = [g for g in qt.segments(scene) if g not in dup.get(scene, {})]
            picks = sorted({segs[int(round(i * (len(segs) - 1) / max(NSEG - 1, 1)))] for i in range(NSEG)})
            amps = []
            for seg in picks:
                fr = taau_frames(scene, seg, cal[scene], LAST - FIRST + 1); ts = sorted(fr); H, W = fr[LAST].shape[-2:]
                ref = {t: _png(_paths(scene, seg, t)["ref"]).to(DEV) for t in ts}
                ei, er = [], []
                for t in ts[1:]:
                    X, Y, ok = grid(scene, seg, t, cal[scene], H, W)
                    dx = luma((fr[t] - sample(fr[t - 1], X, Y))[None])[0, 0]
                    dr = luma((ref[t] - sample(ref[t - 1], X, Y))[None])[0, 0]
                    m = ok & (dx.abs() < TOL); ei.append(dx[m]); er.append(dr[m])
                amps.append(float(torch.cat(er).square().mean().sqrt() / torch.cat(ei).square().mean().sqrt()))
            res[scene] = float(np.mean(amps)); print(scene, f"reference amplification {res[scene]:.3f}", flush=True)
    grp = {}
    for s, v in res.items(): grp.setdefault(GROUPS.get(s, s), []).append(v)
    mean = float(np.mean([np.mean(v) for v in grp.values()]))
    print(f"mean over base-scene groups: {mean:.3f}")
    json.dump({"per_scene": res, "mean": mean}, open(Path(__file__).parent / "research" / "claude_v2_temporal_ref.json", "w"), indent=1)


if __name__ == "__main__":
    main()
