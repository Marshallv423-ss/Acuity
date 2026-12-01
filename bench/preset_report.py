"""Presets (selected on Kodak training images under artifact limits) vs the best competitor setting tuned on the test data itself.
Appends a section to final_results.md and prints a 4K/1080p timing table."""
import torch
from common import *
from shader_ref import acuity_shader
from methods import BASELINES
from gpu_validate import build_wrapper, time_gpu, GPU
import os

TE = list(range(1, 24, 2))
PRESETS = [(1, 'Mild softness - maximum detail', 'blur0.6'), (2, 'Heavy TAA blur', 'blur0.9'), (3, 'Upscaled (67-77%)', 'up67_bilin'),
           (4, 'Upscaled (50%)', 'up50_bicub'), (5, 'Film grain / noisy image', 'blur0.7_noise')]
D = {'Kodak': {k: (d[TE], g[TE]) for k, (d, g) in make_sets(src='kodak').items()}, 'Urban100': make_sets(src='urban')}
md = ['\n### Presets vs best test-tuned competitor (target scenario)\n',
      '| Preset | Scenario | Kodak: Acuity / best competitor | Urban100: Acuity / best competitor | edge overshoot | flicker | noise gain |',
      '|---|---|---|---|---|---|---|']
with torch.no_grad():
    for pid, name, key in PRESETS:
        fn = lambda x: acuity_shader(x, preset=pid)
        cells = []
        for src, sets in D.items():
            d, g = sets[key]
            a = lpips_score(q8(fn(d)), g)
            comp = min((lpips_score(q8(f(d, **{p: v}, **kw)), g), f"{n} {p}={v}") for n, (f, p, vals, kw) in BASELINES.items() for v in vals)
            cells.append(f"{a:.4f} / {comp[0]:.4f} ({comp[1]}) {100 * (comp[0] - a) / comp[0]:+.0f}%")
        w, o = edge_probe(fn)
        row = f"| {name} | {key} | {cells[0]} | {cells[1]} | {o:.1f}% | {temporal_flicker(fn):.2f} | {noise_gain(fn):.2f} |"
        md.append(row); print(row, flush=True)
open('final_results.md', 'a', encoding='utf-8').write('\n'.join(md) + '\n')

G = lambda f: os.path.join(GPU, f)
for W, H in ((3840, 2160), (1920, 1080)):
    rows = [('Acuity (Custom/default)', build_wrapper(1, W, H, 0), ['i0', 1.0, 0.9, 0.0, 0.015, 0.0, 'i0']),
            ('Acuity preset (grain)', build_wrapper(1, W, H, 0), ['i5', 1.0, 0.9, 0.0, 0.015, 0.0, 'i0']),
            ('Acuity ACUITY_FAST', build_wrapper(1, W, H, 1), ['i0', 1.0, 0.9, 0.0, 0.015, 0.0, 'i0']),
            ('CAS (Load)', G('cas_load.hlsl'), [0.0, 1.0, 0, 'i0']), ('CAS (Sample, ReShade-style)', G('cas.hlsl'), [0.0, 1.0, 0, 'i0']),
            ('RCAS (Load)', G('rcas_load.hlsl'), [0.2, 0, 0, 'i0'])]
    res = {n: [] for n, _, _ in rows}
    for r in range(5):
        for n, h, a in rows:
            res[n].append(time_gpu(h, a, W, H, iters=300))
    for n, x in res.items():
        x.sort(); print(f"{W}x{H} {n:28s} median {x[2]:.4f} ms", flush=True)
