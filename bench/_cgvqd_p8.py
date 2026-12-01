"""P8 (ACUITY_ADAPTIVE=1) on CGVQD full frames; same protocol as eval_cgvqd_full.py. -> research/claude_cgvqd_full_p8.json"""
import eval_cgvqd_full as e
from native_baselines import Setting
from pathlib import Path
e.METHODS = [Setting("Input"), Setting("Acuity HQ", (0.8, 0.73, 0.0, 0.0)), Setting("Acuity Lite", (0.8, 0.73, 0.0, 0.0))]
_w = Path.write_text
Path.write_text = lambda self, *a, **k: _w(Path("research/claude_cgvqd_full_p8.json") if self.name == "claude_cgvqd_full.json" else self, *a, **k)
e.main(4)
