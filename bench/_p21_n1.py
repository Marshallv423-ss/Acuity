"""P21 N1 driver: python _p21_n1.py k[b][L] alpha (b: also the band term; L: Laplacian energy, N2; X: cross-pooled Laplacian, N2x) script.py out.json -> runs script's __main__ with candidate_ref.SUPPORT_POOL = (k, alpha)."""
import runpy, sys
import candidate_ref as cr
spec = sys.argv[1]; band = "b" in spec; kind = "lapx" if "X" in spec else ("lap" if "L" in spec else "edge")
cr.SUPPORT_POOL = (int(spec.strip("bLX")), float(sys.argv[2]), band, kind)
sys.argv = [sys.argv[3]] + sys.argv[4:]
runpy.run_path(sys.argv[0], run_name="__main__")
