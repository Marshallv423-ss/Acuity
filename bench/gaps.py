import itertools, torch
from common import *
from shader_ref import acuity_shader
T = list(range(1, 24, 2))
S = {'kodak': {k: (d[T], g[T]) for k, (d, g) in make_sets(src='kodak').items()}, 'urban': make_sets(src='urban')}
def best(src, key, grid):
    d, g = S[src][key]; b = None
    for st, sb, ov, oa, gr in grid:
        with torch.no_grad(): v = lpips_score(q8(acuity_shader(d, st, sb, ov, grain=gr, ov_abs=oa)), g)
        if b is None or v < b[0]: b = (v, st, sb, ov, oa, gr)
    return b
P = itertools.product
print('kodak blur0.6 (LumaSharpen 0.0168)', best('kodak', 'blur0.6', P((0.5, 0.75, 1.0), (0.0, 0.3, 0.6), (0.015, 0.1, 0.25), (0.0, 0.01, 0.02, 0.04), (0.0,))), flush=True)
for src, ref in (('kodak', 0.0515), ('urban', 0.0372)):
    print(f'{src} noise (NIS {ref})', best(src, 'blur0.7_noise', P((0.75, 1.0, 1.5, 2.0), (0.6, 0.9), (0.015, 0.1), (0.0,), (0.0, 0.01, 0.02, 0.03, 0.05))), flush=True)
print('urban up67 (NIS 0.0440)', best('urban', 'up67_bilin', P((0.75, 1.0, 1.25, 1.5, 2.0), (0.3, 0.6, 0.9), (0.015, 0.05, 0.1, 0.2), (0.0, 0.02), (0.0, 0.02))), flush=True)
