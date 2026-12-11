"""P20: _p18_ghost.py (scene cut, disocclusion, subpixel pan trails) with its crops written to research/claude_p20_ghost/
instead of P18's folder. Series labels: "P18 T" = the first shader argument (here P19), extras by file stem.
usage: python _p20_ghost.py out.json p19.fx [extra.fx ...]"""
import sys
from pathlib import Path
src = (Path(__file__).resolve().parent / "_p18_ghost.py").read_text(encoding="utf-8")
assert src.count('"claude_p18_ghost"') == 1
exec(compile(src.replace('"claude_p18_ghost"', '"claude_p20_ghost"'), "_p18_ghost.py", "exec"), {"__name__": "__main__", "__file__": str(Path(__file__).resolve().parent / "_p18_ghost.py")})
