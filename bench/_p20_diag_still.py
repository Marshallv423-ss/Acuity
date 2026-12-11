"""P20 diagnosis (research/P20_RESEARCH.md H1): on the 3 QRISP still segments, does a per-frame reference metric
penalise temporal averaging itself? Per series (input, P19 spatial, P19 temporal) and Strength: mean per-frame
LPIPS / DISTS of frames 22-29 vs the matching reference frame, and LPIPS / DISTS of the 8-frame mean vs the mean
reference. Also the reference's own frame-to-frame RMS (codes).
usage: python _p20_diag_still.py out.json"""
import json, sys
from pathlib import Path
import torch
from _p18_temporal import run, MS
from _th_eval import segments, START, FIRST
from qrisp_train_data import SPLITS, LAST, _paths, _png
from _p17m3_engine_mv import taau_frames, DEV
from restoration_metrics import ImageMetrics
from methods import luma

P19 = Path(__file__).resolve().parent / "baselines" / "AcuityP19.fx"


@torch.inference_mode()
def main(out):
    cals = {}
    for split, (scenes, calf) in SPLITS.items():
        c = json.load(open(Path(__file__).parent / "research" / calf)); cals.update({s: c[s] for s in scenes})
    m = ImageMetrics("cuda", dists=True); res = {}
    sc = lambda a, b: {k: float(torch.as_tensor(v).float().mean()) for k, v in m.score(a[None], b[None]).items() if k in ("lpips", "dists")}
    for scene, seg in segments("still"):
        fr = taau_frames(scene, seg, cals[scene], LAST - START + 1); ts = [t for t in sorted(fr) if t >= FIRST]
        refs = {t: _png(_paths(scene, seg, t)["ref"]).to(DEV) for t in ts}
        rmean = torch.stack([refs[t] for t in ts]).mean(0)
        L = lambda a: luma(a[None])[0, 0]
        rflick = float(torch.stack([L(refs[t]) - L(refs[t - 1]) for t in ts[1:]]).square().mean().sqrt()) * 255
        iflick = float(torch.stack([L(fr[t]) - L(fr[t - 1]) for t in ts[1:]]).square().mean().sqrt()) * 255
        row = {"ref_flicker_codes": rflick, "in_flicker_codes": iflick}
        outs = {"input": {t: fr[t] for t in ts}}
        for S in (0.8, 1.5):
            outs[f"P19 S{S}"] = run((P19, False, False, 0.65), fr, S)
            outs[f"P19 T S{S}"] = run((P19, True, True, 0.65), fr, S)
        for name, ys in outs.items():
            per = [sc(ys[t], refs[t]) for t in ts]
            mean = torch.stack([ys[t] for t in ts]).mean(0)
            row[name] = {"per_frame": {k: sum(p[k] for p in per) / len(per) for k in per[0]},
                         "last": sc(ys[LAST], refs[LAST]), "mean_vs_meanref": sc(mean, rmean),
                         "flicker_codes": float(torch.stack([L(ys[t]) - L(ys[t - 1]) for t in ts[1:]]).square().mean().sqrt()) * 255}
        res[f"{scene}/{seg}"] = row
        print(scene, seg, json.dumps(row)[:1500], flush=True)
        json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
