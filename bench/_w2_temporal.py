"""W2: temporal stability on real temporally upscaled game footage (FH6, AMD FSR 4.1.1, consecutive 480x480 frames).
Without motion vectors the frame-to-frame change cannot be split into motion and flicker exactly, so the measures are
amplification ratios against the unsharpened sequence, compared at matched spatial intensity (g_mid):
  tg     = RMS(out[t+1] - out[t]) / RMS(in[t+1] - in[t])            temporal change amplification
  tg_hf  = the same after a 0.25-0.5 cycles/px high-pass of the frame differences (shimmer/crawl proxy)
  cflick = RMS(corr[t+1] - corr[t]) / RMS(corr[t]), corr = out - in   (correction flicker relative to its size)
Spatial methods run frame by frame; 'P11 HQ temporal' runs the mirror's correction history (candidate_ref.sequence).
usage: python _w2_temporal.py split(fh6_dev|fh6_test) out.json [prefixes...]"""
import json, sys
import numpy as np, torch
import candidate_ref as cr
from candidate_ref import Controls, spatial
import _p9_pareto as pp
from common import q8
import fh6_data
SHIP = pp.SHIP_BAND
cr.BAND = SHIP
RUN, RUNS = 12, 3  # consecutive frames per run, runs per clip


def sequences(split):
    m = fh6_data.MARGIN
    for clip in fh6_data.SPLITS[split]:
        rows = sorted(fh6_data._rows({clip}), key=lambda r: r[1])
        for k in range(RUNS):
            start = int(k * (len(rows) - RUN) / max(RUNS - 1, 1))
            fr = [fh6_data._img(r[2])[:, m:-m, m:-m] for r in rows[start:start + RUN]]
            yield f"{clip[:7]}_{start}", torch.stack(fr).cuda()


def hp(x):  # radial high-pass 0.25-0.5 cycles/px via FFT
    h, w = x.shape[-2:]
    fy = torch.fft.fftfreq(h, device=x.device)[:, None]; fx = torch.fft.fftfreq(w, device=x.device)[None]
    return torch.fft.ifft2(torch.fft.fft2(x) * ((fx * fx + fy * fy).sqrt() >= 0.25)).real


def methods():
    c = {}
    def ship(S, fast):
        def f(x):
            cr.BAND = SHIP
            return torch.cat([spatial(x[i:i + 1], Controls(strength=S), fast) for i in range(x.shape[0])])
        return f
    def temporal(S):
        def f(x):
            cr.BAND = SHIP
            ctl = Controls(strength=S)
            out = cr.sequence([x[i:i + 1] for i in range(x.shape[0])], [(ctl, i, 16.667) for i in range(x.shape[0])], False)
            return torch.cat(out)[:, :3]
        return f
    def p8(S):
        def f(x):
            cr.BAND = None
            try: return torch.cat([spatial(x[i:i + 1], Controls(strength=S), False) for i in range(x.shape[0])])
            finally: cr.BAND = SHIP
        return f
    for S in (0.4, 0.8, 1.6):
        c[f"P11 HQ S{S}"] = ship(S, False); c[f"P11 Lite S{S}"] = ship(S, 2); c[f"P11 HQ temporal S{S}"] = temporal(S)
    for S in (1.6, 4.0): c[f"P8 HQ S{S}"] = p8(S)
    for a in (0.25, 0.5): c[f"USM1.0 a{a}"] = pp.usm(1.0, a)
    for s in (0.25, 0.5): c[f"AMD CAS {s}"] = pp.native("AMD CAS", (s,))
    for s in (1.0, 0.5): c[f"RCAS {s}"] = pp.native("RCAS", (s, False))
    for s in (0.25, 0.5): c[f"NIS {s}"] = pp.native("NIS", (s,))
    for s in (0.65, 1.25): c[f"LumaSharpen {s}"] = pp.native("LumaSharpen", (s, 0.035, 1, 1.0))
    for s in (0.5, 1.0): c[f"AdaptiveSharpen {s}"] = pp.native("AdaptiveSharpen", (s,))
    return c


@torch.inference_mode()
def main(split, out, names=None):
    L = lambda t: cr.perceptual_luma(t, 1)[:, 0]
    ms = methods()
    if names: ms = {k: v for k, v in ms.items() if any(k.startswith(n) for n in names)}
    rows = {}
    for key, x in sequences(split):
        x = q8(x); lx = L(x); dx = lx[1:] - lx[:-1]
        pm = pp.spec_power(lx, .1, .3)
        for name, fn in ms.items():
            y = q8(fn(x)[:, :3].clamp(0, 1)); ly = L(y); dy = ly[1:] - ly[:-1]; corr = ly - lx; dc = corr[1:] - corr[:-1]
            rms = lambda t: float(t.square().mean().sqrt())
            rows.setdefault(name, []).append({"g_mid": float((pp.spec_power(ly, .1, .3) / pm).sqrt().mean()),
                                              "tg": rms(dy) / rms(dx), "tg_hf": rms(hp(dy)) / rms(hp(dx)),
                                              "cflick": rms(dc) / max(rms(corr[:-1]), 1e-9)})
        print(key, flush=True)
    res = {n: {k: float(np.mean([r[k] for r in v])) for k in v[0]} for n, v in rows.items()}
    json.dump(res, open(out, "w"), indent=1)
    for n, v in sorted(res.items()):
        print(f"{n:24s} g {v['g_mid']:.3f} tg {v['tg']:.3f} tg_hf {v['tg_hf']:.3f} cflick {v['cflick']:.3f}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:] or None)
