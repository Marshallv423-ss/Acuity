"""Final head-to-head on held-out Kodak (odd indices, never used for fitting) and unseen Urban100.
Acuity is evaluated through shader_ref (bit-checked against the real HLSL on the GPU)."""
import sys, json, torch
from common import *
from methods import cas, rcas, nis, adaptive_sharpen, lumasharpen
from shader_ref import acuity_shader

TEST_K = list(range(1, 24, 2))
METHODS = [
    ('Acuity 1.0 (default)', lambda x: acuity_shader(x, 1.0)),
    ('Acuity 1.0 fast', lambda x: acuity_shader(x, 1.0, fast=True)),
    ('Acuity 0.5', lambda x: acuity_shader(x, 0.5)),
    ('Acuity 0.75', lambda x: acuity_shader(x, 0.75)),
    ('Acuity 1.5', lambda x: acuity_shader(x, 1.5)),
    ('Acuity 2.0', lambda x: acuity_shader(x, 2.0)),
    ('CAS.fx default (c0,s1)', lambda x: cas(x, 0.0, 1.0)),
    ('CAS best (c1,s0.5)', lambda x: cas(x, 1.0, 0.5)),
    ('RCAS default (0.2)', lambda x: rcas(x, 0.2)),
    ('RCAS best (0.3)', lambda x: rcas(x, 0.3)),
    ('RCAS+denoise best (0.0)', lambda x: rcas(x, 0.0, True)),
    ('NIS default/best (0.5)', lambda x: nis(x, 0.5)),
    ('AdaptiveSharpen default (1.0)', lambda x: adaptive_sharpen(x, 1.0)),
    ('AdaptiveSharpen best (0.6)', lambda x: adaptive_sharpen(x, 0.6)),
    ('LumaSharpen default (0.65)', lambda x: lumasharpen(x, 0.65)),
    ('LumaSharpen best (1.5)', lambda x: lumasharpen(x, 1.5)),
    ('No sharpening', lambda x: x),
]


def run(src):
    sets = make_sets(src=src)
    if src == 'kodak':
        sets = {k: (d[TEST_K], g[TEST_K]) for k, (d, g) in sets.items()}
    rows = []
    for name, fn in METHODS:
        r = evaluate(fn, sets)
        lp = {k: r[k]['lpips'] for k in sets}
        ew, eo = edge_probe(fn)
        row = dict(name=name, lp=lp, mean=sum(lp.values()) / len(lp), ssim=sum(r[k]['ssim'] for k in sets) / len(sets),
                   flick=temporal_flicker(fn, src=src), noise=noise_gain(fn), edge_w=ew, edge_os=eo, haloS=r['sharp_src']['halo'])
        rows.append(row)
        print(f"[{src}] {name:30s} meanLP {row['mean']:.4f} ssim {row['ssim']:.4f} flick {row['flick']:.2f} noise {row['noise']:.2f} "
              f"edge {ew:.2f}px/{eo:.1f}% | " + ' '.join(f"{v:.4f}" for v in lp.values()), flush=True)
    return list(sets.keys()), rows


if __name__ == '__main__':
    out = {}
    md = []
    for src in ('kodak', 'urban'):
        keys, rows = run(src)
        out[src] = rows
        md.append(f"\n### {'Kodak (12 held-out images)' if src == 'kodak' else 'Urban100 (24 unseen images)'}\n")
        md.append('| Method | mean LPIPS ↓ | ' + ' | '.join(keys) + ' | SSIM ↑ | flicker ↓ | noise gain ↓ | edge 10-90% px ↓ | edge overshoot ↓ |')
        md.append('|' + '---|' * (len(keys) + 7))
        for r in rows:
            md.append(f"| {r['name']} | **{r['mean']:.4f}** | " + ' | '.join(f"{r['lp'][k]:.4f}" for k in keys)
                      + f" | {r['ssim']:.4f} | {r['flick']:.2f} | {r['noise']:.2f} | {r['edge_w']:.2f} | {r['edge_os']:.1f}% |")
    json.dump(out, open('final_results.json', 'w'), indent=1)
    open('final_results.md', 'w', encoding='utf-8').write('\n'.join(md) + '\n')
