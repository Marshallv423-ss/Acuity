"""P20 temporal line: _p18_temporal.py's measurement (QRISP TAAU still / moving segments, matched-g_mid grid) with
P19 as the reference. Series: P19 (pixel path), P19 T (temporal, Stability 0.65), plus variants given as
P20_VARIANTS="name=path[:stab],..." (temporal path).
usage: python _p20_temporal.py out.json still|moving   (resumes from out.json)"""
import os, sys
from pathlib import Path
import os as _os, native_baselines as _nb
if _os.environ.get("P20_WORK"):  # per-job compile directory: concurrent jobs must not overwrite each other's HLSL
    _nb.WORK = Path(_os.environ["P20_WORK"]).resolve(); _nb.WORK.mkdir(parents=True, exist_ok=True)
import _p18_temporal as pt

B = Path(__file__).resolve().parent
P19 = B / "baselines" / "AcuityP19.fx"


def series(_):
    s = {} if os.environ.get("P20_NOBASE") else {"P19": (P19, False, False, 0.65), "P19 T": (P19, True, True, 0.65)}
    # P20_NOBASE=1: variants only (merge with a main run by _p20_summary.py main.json main.json variant.json variant.json)
    for item in filter(None, os.environ.get("P20_VARIANTS", "").split(",")):
        name, spec = item.split("=", 1)
        path, _, stab = spec.partition(":")
        s[name] = (Path(path).resolve(), True, True, float(stab or 0.65))
    return s


def _checked(args, **kw):
    """run_checked with up to 3 attempts; prints gpurun's stderr (transient device failures under concurrent GPU jobs)."""
    import subprocess, time
    for k in range(3):
        try: return _nb.run_checked(args, **kw)
        except subprocess.CalledProcessError as e:
            print(f"gpurun failed (attempt {k + 1}): {(e.stderr or '').strip()[:300]}", flush=True)
            if k == 2: raise
            time.sleep(5)


pt.run_checked = _checked

if __name__ == "__main__":
    pt.series = series
    pt.main(sys.argv[1], sys.argv[2], P19)
