"""P21 S2b: luma noise gain in flat (depth-of-field) regions. Same construction as _p21_dof.py (Kodak, DOF sigma 3 half,
upscale blur 0.8); gain = RMS(out(noisy) - out(clean)) / RMS(noisy - clean) over the DOF / focus regions, HQ mirror,
P21_DOF_NOISE codes (default 1). P21_FN_GPU=shader.fx: real shader through gpurun (pixel path, ACUITY_ADAPTIVE as
compiled) instead of the mirror. usage: python _p21_flatnoise.py out.json"""
import json, os, sys
import numpy as np, torch
from pathlib import Path
from PIL import Image
import candidate_ref as cr
from _p21_dof import gblur, luma, B, dev
NOISE = float(os.environ.get("P21_DOF_NOISE", "1"))
GPU = os.environ.get("P21_FN_GPU")


def run(x, S):
    if not GPU:
        return cr.spatial(x, cr.Controls(strength=S))
    from acuity_gpu import draw
    return draw(x[0], cr.Controls(strength=S), compute=False, shader=Path(GPU).resolve())[:3][None].to(x.device)


def main(out):
    res = {}
    for ad in ((1,) if GPU else (0, 1)):
        cr.ADAPTIVE = ad
        for S in (0.8, 1.6, 2.4):
            g_dof, g_foc = [], []
            for i, f in enumerate(sorted((B / "ext" / "kodak").glob("*.png"))):
                img = torch.from_numpy(np.asarray(Image.open(f).convert("RGB"), dtype=np.float32) / 255).permute(2, 0, 1)[None].to(dev)
                w = img.shape[3]; xs = torch.arange(w, device=dev, dtype=torch.float32)
                m = (torch.sigmoid((xs - w / 2) / 6.0) if i % 2 == 0 else torch.sigmoid((w / 2 - xs) / 6.0)).view(1, 1, 1, w)
                clean = gblur(img * (1 - m) + gblur(img, 3.0) * m, 0.8).clamp(0, 1)
                gen = torch.Generator(device=dev).manual_seed(i)
                noisy = (clean + NOISE * torch.randn(clean.shape, generator=gen, device=dev) / 255).clamp(0, 1)
                band = (xs - w / 2).abs() > 32; dof = (m[0, 0, 0] >= 0.5) & band; foc = (m[0, 0, 0] < 0.5) & band
                dn = (luma(noisy) - luma(clean))[0]
                do = (luma(run(noisy, S)) - luma(run(clean, S)))[0]
                g_dof.append(float(do[:, dof].square().mean().sqrt() / dn[:, dof].square().mean().sqrt()))
                g_foc.append(float(do[:, foc].square().mean().sqrt() / dn[:, foc].square().mean().sqrt()))
            res[f"A{ad} S{S}"] = {"dof": float(np.mean(g_dof)), "focus": float(np.mean(g_foc))}
            print(f"A{ad} S{S} noise gain DOF {np.mean(g_dof):.3f} focus {np.mean(g_foc):.3f}", flush=True)
    Path(out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
