"""P21 temporal line: _p18_temporal.py's measurement (QRISP TAAU still / moving segments, Strength grid) with P20 as
the reference. Series: P20 (pixel path, = P19 spatial), P20 T (shipping temporal default), plus temporal variants
P21_VARIANTS="name=path[:stab],...". P21_NOBASE=1: variants only (merge by name in _p21_summary.py). P21_MS: frame time (default 16.7 ms). P21_MSJIT="lo,hi": variable frame time. P21_FG=1: frame generation (interpolated frame between real frames, half the frame time, scored on real frames).
usage: python _p21_temporal.py out.json still|moving   (resumes from out.json)"""
import os, sys
from pathlib import Path
import native_baselines as _nb
if os.environ.get("P20_WORK"):
    _nb.WORK = Path(os.environ["P20_WORK"]).resolve(); _nb.WORK.mkdir(parents=True, exist_ok=True)
import _p18_temporal as pt
import _p20_temporal as p20t  # its run_checked retry wrapper

B = Path(__file__).resolve().parent
P20 = B / "baselines" / "AcuityP20.fx"


def series(_):
    s = {} if os.environ.get("P21_NOBASE") else {"P20": (P20, False, False, 0.65), "P20 T": (P20, True, True, 0.65)}
    for item in filter(None, os.environ.get("P21_VARIANTS", "").split(",")):
        name, spec = item.split("=", 1)
        path, _, stab = spec.partition(":")
        s[name] = (Path(path).resolve(), True, True, float(stab or 0.65))
    return s


if __name__ == "__main__":
    pt.series = series
    if os.environ.get("P21_MS"):  # frame time in ms (default 16.7 = 60 fps); still segments: same TAAU frames, history weight per frame changes
        pt.MS = float(os.environ["P21_MS"])
    if os.environ.get("P21_MSJIT"):  # variable frame time: per-frame ms uniform in [lo, hi], seeded by the frame index
        import random
        lo, hi = (float(v) for v in os.environ["P21_MSJIT"].split(","))
        _args = pt.args_for
        pt.args_for = lambda ctl, temporal, frame=0, ms=16.7: _args(ctl, temporal, frame=frame, ms=random.Random(frame).uniform(lo, hi))
    if os.environ.get("P21_FG"):  # frame generation after ReShade: an interpolated frame (mean of neighbours) between real
        _run = pt.run           # frames at half the frame time; scored on the real frames only
        pt.MS = pt.MS / 2
        def run_fg(spec, frames, S):
            ts = sorted(frames); nf = {}
            for i, t in enumerate(ts):
                nf[2 * t] = frames[t]
                if i + 1 < len(ts): nf[2 * t + 1] = 0.5 * (frames[t] + frames[ts[i + 1]])
            first = pt.FIRST; pt.FIRST = 2 * first
            try: r = _run(spec, nf, S)
            finally: pt.FIRST = first
            return {k // 2: v for k, v in r.items() if k % 2 == 0}
        pt.run = run_fg
    pt.main(sys.argv[1], sys.argv[2], P20)
