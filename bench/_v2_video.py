"""Framework v2, video-metric line (research/P17_RESEARCH.md, cycle TH video line extended to spatial candidates):
ColorVideoVDP JOD and CGVQM-5 of P16 vs CB j on QRISP TAAU sequences (frames 12-29 vs the 1080p reference), each at the
Strength giving matched g_mid 1.15 / 1.25 on that segment (interpolated from claude_v2_temporal_cbj.json).
Segments: the first and middle `_v2_temporal.py` pick of each scene, plus the 2 static segments.
usage: python _v2_video.py out.json   (resumes)"""
import json, sys
from pathlib import Path
import numpy as np, torch
import ng_proto as ng
import candidate_ref as cr
import p17_sets as ps
import video_metrics as vm
from qrisp_train_data import SPLITS, LAST, _paths, _png
from _p17m3_engine_mv import taau_frames, DEV
from common import q8

FIRST_V, TARGETS = 12, (1.15, 1.25)
MAKE = {"P15 HQ": ng.p15, "CB j": lambda S: ps._with_ch_gated(ps._cb_g_core(S), 0.5, S, 1.0, 1.4)}
STILL = (("ScifiBaseStartStop", "0011"), ("SunTemple", "0032"))


def s_at(rows, series, t):
    rr = sorted([(v["g_mid"], float(n.rsplit(" S", 1)[1])) for n, v in rows.items() if n.rsplit(" S", 1)[0] == series])
    g = [a for a, _ in rr]
    return float(np.interp(t, g, [b for _, b in rr])) if g[0] <= t <= g[-1] else None


@torch.inference_mode()
def main(out):
    T = json.load(open(Path(__file__).parent / "research" / "claude_v2_temporal_cbj.json"))["segments"]
    segs = [(sc, list(v)[i]) for sc, v in T.items() for i in sorted({0, len(v) // 2})] + list(STILL)
    cals = {}
    for split, (scenes, calf) in SPLITS.items():
        c = json.load(open(Path(__file__).parent / "research" / calf)); cals.update({s: c[s] for s in scenes})
    still = json.load(open(Path(__file__).parent / "research" / "claude_v2_static_flicker_cbj.json"))
    res = json.load(open(out)) if Path(out).exists() else {}
    for scene, seg in segs:
        key = f"{scene}/{seg}"
        if key in res: continue
        rows = T[scene][seg]["rows"] if seg in T.get(scene, {}) else still[key]["rows"]
        fr = taau_frames(scene, seg, cals[scene], LAST - FIRST_V + 1); ts = list(range(FIRST_V, LAST + 1))
        ref = torch.stack([_png(_paths(scene, seg, t)["ref"]).to(DEV) for t in ts]); inp = torch.stack([fr[t] for t in ts])
        r = {"input": {"jod": vm.cvvdp_jod(inp, ref), "cgvqm5": vm.cgvqm_q(inp, ref, 5)}}
        for s, mk in MAKE.items():
            for t in TARGETS:
                S = s_at(rows, s, t)
                if S is None: continue
                fn = mk(S); y = torch.stack([q8(fn(fr[u][None])[:, :3].clamp(0, 1))[0] for u in ts])
                r[f"{s} {t}"] = {"S": S, "jod": vm.cvvdp_jod(y, ref), "cgvqm5": vm.cgvqm_q(y, ref, 5)}
        res[key] = r
        print(key, " ".join(f"{n}: {v['jod']:.4f}/{v['cgvqm5']:.2f}" for n, v in r.items()), flush=True)
        json.dump(res, open(out, "w"), indent=0)


if __name__ == "__main__":
    main(sys.argv[1])
