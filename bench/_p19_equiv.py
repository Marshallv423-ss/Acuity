"""_equiv_gpu.py through the P18 harness (gpu/gpurun_p18.exe: edge-directed pre-pass on the compute path; the old
runner fails on P18+ compute cases). EQUIV_BASE=path replaces production Acuity.fx as the base shader.
usage: [EQUIV_BASE=base.fx] python _p19_equiv.py candidate.fx [out.json] [compute]"""
import os, sys, runpy
from pathlib import Path
import native_baselines, acuity_gpu
from _p18_consistency import RUNNER
native_baselines.RUNNER = RUNNER  # P18 harness (edge-directed pre-pass on the compute path)
if os.environ.get("EQUIV_BASE"): acuity_gpu.SHADER = Path(os.environ["EQUIV_BASE"]).resolve()  # replaces production as the base
sys.argv = ["_equiv_gpu.py", *sys.argv[1:]]
runpy.run_path("_equiv_gpu.py", run_name="__main__")
