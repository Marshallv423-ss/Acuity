"""NG-2: compact band-pass correction kernels fitted to the dev real-render restoration target (claude_ng_spectra.json),
and the 2-D response analysis of every candidate kernel (DC, radial mean, axis/diagonal anisotropy, Nyquist).
Targets (real-render dev families, i.e. CGVQD dev + FH6 dev + splat dev; BSDS excluded):
  T_energy(f) = mean(ideal - 1)        energy the reference has over the input
  T_reliable(f) = mean((ideal - 1) * coh)  the part that is linearly predictable from the input
Kernels are least-squares fits on the full frequency plane to the isotropic target, D4-symmetric, DC-free,
scaled so the radial peak equals P15's band peak (0.712). -> research/claude_ng_kernels.json"""
import json
import numpy as np
from ng_proto import d4_orbits, kernel_from

P15_PEAK = 0.712


def spectra_target(kind):
    d = json.load(open("research/claude_ng_spectra.json"))
    e = np.array(d["edges"]); fc = 0.5 * (e[1:] + e[:-1])
    fams = [k for k in d["families"] if not k.startswith("bsds")]
    if kind == "energy":
        t = np.mean([np.array(d["families"][k]["ideal"]) - 1 for k in fams], 0)
    else:
        t = np.mean([(np.array(d["families"][k]["ideal"]) - 1) * np.array(d["families"][k]["coh"]) for k in fams], 0)
    return lambda f: np.interp(f, fc, t, left=0.0, right=t[-1])


def fit_d4(target, r, n=64):
    orbits = d4_orbits(r)
    f = np.fft.fftfreq(n); FX, FY = np.meshgrid(f, f)
    T = target(np.sqrt(FX ** 2 + FY ** 2))
    A = np.stack([sum(np.cos(2 * np.pi * (FX * dx + FY * dy)) - 1 for dx, dy in o).ravel() for o in orbits], 1)
    w = np.linalg.lstsq(A, -T.ravel(), rcond=None)[0]  # hp = -sum w (t - c): response sum w (1 - cos)
    return -kernel_from(w, orbits, r)  # high-pass kernel (positive centre)


def response(K, n=128):
    r = K.shape[0] // 2
    f = np.fft.fftfreq(n); FX, FY = np.meshgrid(f, f)
    H = sum(K[j, i] * np.cos(2 * np.pi * (FX * (i - r) + FY * (j - r))) for j in range(K.shape[0]) for i in range(K.shape[1]))
    R = np.sqrt(FX ** 2 + FY ** 2)
    edges = np.linspace(0, 0.5, 21); fc = 0.5 * (edges[1:] + edges[:-1])
    idx = np.digitize(R, edges) - 1
    rad = [float(H[idx == i].mean()) for i in range(20)]
    lo = [float(H[idx == i].min()) for i in range(20)]; hi = [float(H[idx == i].max()) for i in range(20)]
    ax = lambda fr: float(sum(K[j, i] * np.cos(2 * np.pi * fr * (i - r)) for j in range(K.shape[0]) for i in range(K.shape[1])))
    dg = lambda fr: float(sum(K[j, i] * np.cos(2 * np.pi * fr / np.sqrt(2) * ((i - r) + (j - r))) for j in range(K.shape[0]) for i in range(K.shape[1])))
    peak = int(np.argmax(rad))
    return {"fc": fc.tolist(), "radial": rad, "min": lo, "max": hi, "dc": float(K.sum()), "peak_f": float(fc[peak]),
            "peak": rad[peak], "nyq_axis": ax(0.5), "nyq_diag": dg(0.5), "axis_0.3": ax(0.3), "diag_0.3": dg(0.3),
            "aniso_0.3": float(hi[11] / max(lo[11], 1e-9)), "low_0.12_rel": float(np.interp(0.12, fc, rad) / rad[peak]),
            "nyq_rel": float(rad[-1] / rad[peak])}


def gauss_kernel(s, r=4):
    t = np.arange(-r, r + 1); g = np.exp(-t * t / (2 * s * s)); g /= g.sum(); return np.outer(g, g)


def dog(s1, s2, fine=0.0, r=4):
    d = np.zeros((2 * r + 1, 2 * r + 1)); d[r, r] = 1
    g1, g2 = gauss_kernel(s1, r), gauss_kernel(s2, r)
    return (g1 - g2) + fine * (d - g1)


def p15_band():
    b = np.array([0.1, 0.1, 0.6, 0.1, 0.1]); K = -np.outer(b, b); K[2, 2] += 1; return K


def normalize(K):
    return K * (P15_PEAK / response(K)["peak"])


def kernels():
    ks = {"P15 band": p15_band()}
    for kind in ("energy", "reliable"):
        T = spectra_target(kind)
        for r in (2, 3):
            ks[f"fit {kind} {2 * r + 1}x{2 * r + 1}"] = normalize(fit_d4(T, r))
    for s1, s2, fine in ((0.6, 0.9, 0.0), (0.6, 1.2, 0.0), (0.7, 1.4, 0.0), (0.5, 1.0, 0.0), (0.6, 1.2, 0.25)):
        ks[f"DoG {s1}/{s2} f{fine}"] = normalize(dog(s1, s2, fine))
    return ks


if __name__ == "__main__":
    out = {}
    for name, K in kernels().items():
        r = response(K); r["kernel"] = K.round(6).tolist(); out[name] = r
        print(f"{name:22s} peak {r['peak']:.3f}@{r['peak_f']:.3f} low.12 {r['low_0.12_rel']:.2f} nyq {r['nyq_rel']:.2f} "
              f"(axis {r['nyq_axis']:.2f} diag {r['nyq_diag']:.2f}) aniso.3 {r['aniso_0.3']:.2f} dc {r['dc']:.1e}")
    for k in ("energy", "reliable"):
        T = spectra_target(k); f = np.linspace(0.025, 0.475, 10)
        print(f"target {k}: " + " ".join(f"{x:.3f}:{v / max(T(np.linspace(0, .5, 101))):.2f}" for x, v in zip(f, T(f))))
    json.dump(out, open("research/claude_ng_kernels.json", "w"), indent=0)
