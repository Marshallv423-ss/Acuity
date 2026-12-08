"""NG artefact checks on DEV material for P15 and the NG candidates at a Strength sweep (compare at matched intensity):
 probes  : edge width / overshoot / ringing / halo (exp_spatial.edge_stats), flat-noise gain, texture amplitude
           (blurred cosine panels, horizontal and diagonal: rotational consistency)
 hud     : _w1_hud protocol (synthetic HUD over dev renders): HUD change RMS / p99 / max vs scene g_mid
 temporal: _w2_temporal protocol (FH6 dev, consecutive frames): tg_hf shimmer proxy, cflick
Usage: python _ng_checks.py <probes|hud|temporal> <out.json>"""
import json, sys
import numpy as np, torch
import torch.nn.functional as F
import candidate_ref as cr
import ng_proto as ng
import _p9_pareto as pp
from common import q8
from methods import luma

NG1 = np.array(json.load(open("research/claude_ng_candidate_ng1.json"))["kernel"])


def methods():
    c = {}
    for S in (0.4, 0.8, 1.2, 1.6, 2.4):
        c[f"P15 HQ S{S}"] = ng.p15(S)
        c[f"NG1 HQ S{S}"] = ng.in_p15(lambda y: ng.conv(y, NG1), S)
        c[f"B1n HQ S{S}"] = ng.in_p15(ng.directional(), S)
    for a in (0.25, 0.5): c[f"USM1.0 a{a}"] = pp.usm(1.0, a)
    return c


@torch.inference_mode()
def probes(out):
    from restoration_probes import noise_probes, texture_probes, amplitude, signal_std
    from exp_spatial import edge_stats
    noise = noise_probes(); rows, waves, target, tex_src = texture_probes(); tt = amplitude(target, waves)
    res = {}
    for key, fn in methods().items():
        g = [signal_std(q8(fn(n[None]))[0], luma) / signal_std(n, luma) for k, l, s, n in noise if k == "luma"]
        amp = (amplitude(q8(fn(tex_src)), waves) / tt).tolist()
        e = edge_stats(fn)
        res[key] = {**e, "noise_gain": float(max(g)), "tex_h": [round(a, 3) for (cy, o), a in zip(rows, amp) if o == "horizontal"],
                    "tex_d": [round(a, 3) for (cy, o), a in zip(rows, amp) if o == "diagonal"]}
        print(f"{key:14s} width {e['width_px']:.2f} over {e['overshoot_pct']:.2f} ring {e['ring_rms_pct']:.3f} halo {e['halo_width_px']:.2f} "
              f"| ng {max(g):.3f} | h {res[key]['tex_h']} d {res[key]['tex_d']}", flush=True)
    json.dump(res, open(out, "w"), indent=1)


def hud(out):
    import _w1_hud as w
    w.methods = methods
    w.main(out)


def temporal(out):
    import _w2_temporal as w
    def ms():
        c = {}
        for k, f in methods().items():
            c[k] = (lambda f: lambda x: torch.cat([f(x[i:i + 1]) for i in range(x.shape[0])]))(f)
        return c
    w.methods = ms
    w.main("fh6_dev", out)


if __name__ == "__main__":
    {"probes": probes, "hud": hud, "temporal": temporal}[sys.argv[1]](sys.argv[2])
