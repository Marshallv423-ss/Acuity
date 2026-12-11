"""Write a P20x variant: python _p20_variant.py NAME X_A=v [X_B=v ...] -> ext/p20work/AcuityP20v_NAME.fx (byte copy with
the named '#define X_* default' lines changed; nothing else touched)."""
import re, sys
from pathlib import Path
B = Path(__file__).resolve().parent
src = (B / "experimental" / "AcuityP20x.fx").read_bytes()
for kv in sys.argv[2:]:
    k, v = kv.split("=")
    src, n = re.subn(rb"#define " + k.encode() + rb" [^\r\n]+", b"#define " + k.encode() + b" " + v.encode(), src, count=1)
    assert n == 1, k
out = B / "ext" / "p20work" / f"AcuityP20v_{sys.argv[1]}.fx"; out.write_bytes(src); print(out)
