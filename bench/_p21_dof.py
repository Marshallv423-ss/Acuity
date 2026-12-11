"""P21 S2: does regional adaptation sharpen intentional blur (depth of field)? Kodak (24), reference = image with a
DOF region (Gaussian sigma 3 inside a soft vertical half-plane mask, alternating side), input = reference with
upscaling blur (Gaussian sigma 0.8) + Gaussian noise P21_DOF_NOISE/255 (default 1, seeded). Mirror (candidate_ref.spatial, HQ), adaptive
(ACUITY_ADAPTIVE 1) vs fixed (0), Strength grid. Per region (focus / DOF, 32 px band at the boundary excluded):
luma RMSE vs reference (codes), and the RMS change applied in the DOF region.
usage: python _p21_dof.py out.json"""
import json, sys
import numpy as np, torch
from pathlib import Path
from PIL import Image
import os
import candidate_ref as cr
NOISE = float(os.environ.get("P21_DOF_NOISE", "1"))

B = Path(__file__).resolve().parent
dev = "cuda" if torch.cuda.is_available() else "cpu"


def gblur(x, s):
    r = int(3 * s + 0.5); t = torch.arange(-r, r + 1, dtype=torch.float32, device=x.device)
    k = torch.exp(-t * t / (2 * s * s)); k = k / k.sum()
    c = x.shape[1]
    x = torch.nn.functional.conv2d(torch.nn.functional.pad(x, (r, r, 0, 0), mode="reflect"), k.view(1, 1, 1, -1).repeat(c, 1, 1, 1), groups=c)
    return torch.nn.functional.conv2d(torch.nn.functional.pad(x, (0, 0, r, r), mode="reflect"), k.view(1, 1, -1, 1).repeat(c, 1, 1, 1), groups=c)


def luma(x): return 0.2126 * x[:, 0] + 0.7152 * x[:, 1] + 0.0722 * x[:, 2]


def main(out):
    rows = []
    for i, f in enumerate(sorted((B / "ext" / "kodak").glob("*.png"))):
        img = torch.from_numpy(np.asarray(Image.open(f).convert("RGB"), dtype=np.float32) / 255).permute(2, 0, 1)[None].to(dev)
        h, w = img.shape[2:]
        xs = torch.arange(w, device=dev, dtype=torch.float32)
        m = torch.sigmoid((xs - w / 2) / 6.0) if i % 2 == 0 else torch.sigmoid((w / 2 - xs) / 6.0)  # DOF weight
        m = m.view(1, 1, 1, w)
        ref = img * (1 - m) + gblur(img, 3.0) * m
        g = torch.Generator(device=dev).manual_seed(i)
        inp = (gblur(ref, 0.8) + NOISE * torch.randn(ref.shape, generator=g, device=dev) / 255).clamp(0, 1)
        band = (xs - w / 2).abs() > 32
        focus = (m[0, 0, 0] < 0.5) & band; dof = (m[0, 0, 0] >= 0.5) & band
        rec = {"image": f.name}
        for ad in tuple(int(a) for a in os.environ.get("P21_DOF_AD", "0,1").split(",")):
            cr.ADAPTIVE = ad
            for S in (0.0, 0.8, 1.6, 2.4):
                o = cr.spatial(inp, cr.Controls(strength=S)) if S > 0 else inp
                e = (luma(o) - luma(ref))[0] * 255; d = (luma(o) - luma(inp))[0] * 255
                rec[f"A{ad} S{S}"] = {"focus": float(e[:, focus].square().mean().sqrt()), "dof": float(e[:, dof].square().mean().sqrt()),
                                       "dof_change": float(d[:, dof].square().mean().sqrt()), "focus_change": float(d[:, focus].square().mean().sqrt())}
        rows.append(rec); print(f.name, {k: round(v["dof"], 3) for k, v in rec.items() if k != "image"}, flush=True)
    Path(out).write_text(json.dumps(rows, indent=1))
    for k in [k for k in rows[0] if k != "image"]:
        print(k, " ".join(f"{q} {np.mean([r[k][q] for r in rows]):.4f}" for q in ("focus", "dof", "focus_change", "dof_change")))


if __name__ == "__main__":
    main(sys.argv[1])
