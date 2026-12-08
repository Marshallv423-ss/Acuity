"""NG-1 (next-generation research, 2026-12-02): empirical restoration transfer functions on DEV data only.
For aligned (input, reference) luma pairs, radially binned over |f| (cycles/px), pooled per family:
  ideal  = sqrt(E|R|^2 / E|X|^2)         amplitude gain the reference has over the input
  wiener = Re E[R X*] / E|X|^2            optimal linear (MSE) restoration response
  coh    = |E[R X*]|^2 / (E|X|^2 E|R|^2)  fraction of reference energy at f predictable from the input
Also the radial response of the P15 kernels. -> research/claude_ng_spectra.json
Usage: python _ng_spectra.py [splits...] (default dev fh6_dev splat_dev bsds_val)"""
import json, math, sys
import numpy as np, torch
from _p9_pareto import data
from methods import luma

NB = 32
EDGES = np.linspace(0, 0.5, NB + 1)


def radial(y):
    h, w = y.shape[-2:]
    fy = torch.fft.fftfreq(h, device=y.device)[:, None]; fx = torch.fft.fftfreq(w, device=y.device)[None]
    return (fx * fx + fy * fy).sqrt()


def accumulate(acc, x, r):
    lx, lr = luma(x)[:, 0], luma(r)[:, 0]
    h, w = lx.shape[-2:]
    win = torch.hann_window(h, device=x.device)[:, None] * torch.hann_window(w, device=x.device)[None]
    X = torch.fft.fft2((lx - lx.mean((-2, -1), keepdim=True)) * win)
    R = torch.fft.fft2((lr - lr.mean((-2, -1), keepdim=True)) * win)
    rad = radial(lx)
    idx = torch.bucketize(rad.flatten(), torch.tensor(EDGES[1:-1], device=x.device, dtype=rad.dtype))
    valid = (rad.flatten() <= 0.5)
    for name, v in (("xx", X.abs() ** 2), ("rr", R.abs() ** 2), ("rx_re", (R * X.conj()).real), ("rx_im", (R * X.conj()).imag)):
        s = torch.zeros(NB, device=x.device, dtype=torch.float64)
        s.index_add_(0, idx[valid], v.flatten(-2)[..., valid].double().sum(0))
        acc[name] = acc.get(name, 0) + s.cpu().numpy()


def summarize(acc):
    xx, rr, re, im = acc["xx"], acc["rr"], acc["rx_re"], acc["rx_im"]
    return {"ideal": np.sqrt(rr / xx).tolist(), "wiener": (re / xx).tolist(), "coh": ((re ** 2 + im ** 2) / (xx * rr)).tolist()}


def kernel_response(K, f):
    """Radial mean of the 2-D DTFT of a centred kernel K (rows y, cols x) at |f| = f (over 64 angles)."""
    r = K.shape[0] // 2
    th = np.linspace(0, np.pi / 2, 64)
    out = []
    for fr in f:
        wx, wy = 2 * np.pi * fr * np.cos(th), 2 * np.pi * fr * np.sin(th)
        acc = 0
        for j in range(K.shape[0]):
            for i in range(K.shape[1]):
                acc = acc + K[j, i] * np.cos(wx * (i - r) + wy * (j - r))
        out.append((float(acc.mean()), float(acc.min()), float(acc.max())))
    return out


def p15_kernels():
    k1, k2, k3 = 3.070841, 0.654235, -0.555077
    near = np.zeros((5, 5)); near[2, 2] = 1; near[1, 2] = near[3, 2] = near[2, 1] = near[2, 3] = -0.25
    diag = np.zeros((5, 5)); diag[2, 2] = 1
    for p in ((1, 1), (1, 3), (3, 1), (3, 3)): diag[p] = -0.25
    far = np.zeros((5, 5)); far[2, 2] = 1
    for p in ((0, 2), (4, 2), (2, 0), (2, 4)): far[p] = -0.25
    b1 = np.array([0.1, 0.1, 0.6, 0.1, 0.1]); band = -np.outer(b1, b1); band[2, 2] += 1
    return {"P15 pixel (HQ fit)": k1 * near + k2 * diag + k3 * far, "P15 band (x4)": 4 * band, "Lite pixel (x3.75)": 3.75 * near}


@torch.inference_mode()
def main(splits):
    out = {"edges": EDGES.tolist(), "families": {}}
    for sp in splits:
        accs = {}
        for grp, x, r in data(sp):
            fam = f"{sp}:{grp}"
            accumulate(accs.setdefault(fam, {}), x, r)
        for fam, a in accs.items():
            out["families"][fam] = summarize(a)
            print(fam, flush=True)
    fc = 0.5 * (EDGES[1:] + EDGES[:-1])
    out["kernels"] = {k: kernel_response(K, fc) for k, K in p15_kernels().items()}
    json.dump(out, open("research/claude_ng_spectra.json", "w"), indent=0)
    for fam, s in out["families"].items():
        print(f"== {fam}")
        for i in range(0, NB, 3):
            print(f"  f {fc[i]:.3f} ideal {s['ideal'][i]:.3f} wiener {s['wiener'][i]:.3f} coh {s['coh'][i]:.3f}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["dev", "fh6_dev", "splat_dev", "bsds_val"])
