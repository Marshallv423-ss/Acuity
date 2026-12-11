"""Write a P21x variant: python _p21_variant.py NAME X_A=v [X_B=v ...] -> ext/p21work/AcuityP21v_NAME.fx (byte copy of
experimental/AcuityP21x.fx with the named '#define X_* default' lines changed; nothing else touched)."""
import re, sys
from pathlib import Path
B = Path(__file__).resolve().parent
src = (B / "experimental" / "AcuityP21x.fx").read_bytes()
for kv in sys.argv[2:]:
    k, v = kv.split("=")
    src, n = re.subn(rb"#define " + k.encode() + rb" [^\r\n]+", b"#define " + k.encode() + b" " + v.encode(), src, count=1)
    assert n == 1, k
out = B / "ext" / "p21work" / f"AcuityP21v_{sys.argv[1]}.fx"; out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(src); print(out)
