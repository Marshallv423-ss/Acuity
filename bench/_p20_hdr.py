"""P20 H7 (research/P20_RESEARCH.md): chroma restoration in HDR10 / HLG / scRGB. SDR test pairs (input, reference) are
converted to each HDR encoding (sRGB -> linear Rec.709, paper white 203 nits; HDR10: Rec.2020 PQ, 10-bit; HLG: Rec.2020,
reference white at signal 0.75, 10-bit; scRGB: linear Rec.709, 1.0 = 80 nits), run through the shader (pixel path), and
converted back. Scores vs the SDR reference: LPIPS, DISTS, colour-difference RMSE (codes, RGB - luma) and the share of
non-finite / out-of-gamut outputs; plus mean |HDR result - SDR result| (codes) as a consistency check.
usage: python _p20_hdr.py out.json shaderA shaderB [sets...]"""
import json, sys, torch
from pathlib import Path
import os as _os, native_baselines as _nb
if _os.environ.get("P20_WORK"):  # per-job compile directory: concurrent jobs must not overwrite each other's HLSL
    _nb.WORK = Path(_os.environ["P20_WORK"]).resolve(); _nb.WORK.mkdir(parents=True, exist_ok=True)
from _p9_pareto import data
from acuity_gpu import draw as _draw


def draw(*a, **k):  # one retry: gpurun fails transiently when several GPU jobs share the device
    try: return _draw(*a, **k)
    except Exception: return _draw(*a, **k)
from candidate_ref import Controls, encode_hdr, decode_hdr
from restoration_metrics import ImageMetrics
from methods import luma
from common import q8

M709_2020 = torch.tensor([[0.6274, 0.3293, 0.0433], [0.0691, 0.9195, 0.0114], [0.0164, 0.0880, 0.8956]])
WHITE = 203.0
HLG_W = 0.26496256  # HLG inverse OETF of 0.75


def s2l(x): return torch.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)
def l2s(x): x = x.clamp(0, 1); return torch.where(x <= 0.0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - 0.055)
def mat(m, x): return torch.einsum("ij,jhw->ihw", m.to(x.device), x)


def to_space(x, space):
    lin = s2l(x)
    if space == 2: return lin * (WHITE / 80.0)
    l20 = mat(M709_2020, lin)
    if space == 3: q = encode_hdr(l20 * (WHITE / 10000.0), 3)
    else: q = encode_hdr(l20 * HLG_W, 4)
    return torch.round(q * 1023) / 1023


def from_space(y, space):
    if space == 2: lin = y * (80.0 / WHITE)
    else:
        l20 = decode_hdr(y.clamp(0, 1), space) / ((WHITE / 10000.0) if space == 3 else HLG_W)
        lin = mat(torch.linalg.inv(M709_2020), l20)
    return l2s(lin)


@torch.inference_mode()
def main(out, sa, sb, sets):
    m = ImageMetrics("cuda", dists=True); res = json.load(open(out)) if Path(out).exists() else {}
    shaders = {"A": Path(sa).resolve(), "B": Path(sb).resolve()}
    cd = lambda a: a - luma(a[None])[0]
    for split in sets:
        if split in res: continue
        acc = {}
        n = 0
        for grp, x, ref in data(split):
            for i in range(min(x.shape[0], 4)):
                if n >= 24: break
                n += 1; xi, ri = x[i], ref[i]
                outs = {}
                for S in (0.8, 1.6):
                    ctl = Controls(strength=S)
                    sdr = q8(draw(xi, ctl, compute=False, space=1, shader=shaders["A"])[:3].clamp(0, 1)[None])[0]
                    outs[f"SDR S{S}"] = sdr
                    for space in tuple(int(v) for v in _os.environ.get("P20_HDR_SPACES", "3,4,2").split(",")):  # P21: optional subset
                        xin = to_space(xi, space)
                        for k, sh in shaders.items():
                            y = draw(xin, ctl, compute=False, space=space, shader=sh)[:3]
                            bad = float((~torch.isfinite(y)).float().mean())
                            y = torch.nan_to_num(y, 0, 0, 0)
                            outs[f"{k} sp{space} S{S}"] = (q8(from_space(y, space).clamp(0, 1)[None])[0], bad)
                for name, v in outs.items():
                    y, bad = (v, 0.0) if not isinstance(v, tuple) else v
                    sc = m.score(y[None], ri[None])
                    r = {"lpips": float(torch.as_tensor(sc["lpips"]).mean()), "dists": float(torch.as_tensor(sc["dists"]).mean()),
                         "crmse": float((cd(y) - cd(ri)).square().mean().sqrt()) * 255, "bad": bad}
                    S = name.rsplit(" S", 1)[1]
                    r["dev_sdr"] = float((y - outs[f"SDR S{S}"]).abs().mean()) * 255
                    for kk, vv in r.items(): acc.setdefault(name, {}).setdefault(kk, []).append(vv)
            if n >= 24: break
        res[split] = {name: {k: sum(v) / len(v) for k, v in d.items()} for name, d in acc.items()}
        res[split]["tiles"] = n
        print(split, n, {k: round(v["lpips"], 5) for k, v in res[split].items() if k != "tiles"}, flush=True)
        json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:] or ["qrisp_train", "gameir_test", "arm_nss", "srgd_test", "fh6_dev", "dev"])
