"""D3D11 timing of Acuity tiers and the competitors in ReShade normal mode vs Performance Mode (--spec-constants, default
UI values baked; ACUITY_PERF_MODE=1). AMD CAS/RCAS/NIS are AMD/NVIDIA reference HLSL with constant buffers in both runs;
only .fx effects (Acuity, LumaSharpen, ReShade CAS, AdaptiveSharpen, Original Acuity) change.
usage: ACUITY_PERF_MODE=0|1 python _time_perfmode.py out.json"""
import sys
from pathlib import Path
import time_claude as t
S = t.SHADER
t.acuity_entries = lambda: {f"Acuity {n} {m}": (S, f, False, False, a) for n, f in (("HQ", 0), ("Fast", 1), ("Lite", 2))
                            for m, a in (("fixed", 0), ("default", 1))}
t.main(repeat=9, out=Path(sys.argv[1]))
