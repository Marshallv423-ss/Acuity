"""P21 T11 probe: does the temporal default (P20/P21 history) already damp the W32 noise amplification? Kodak (first 8),
one half defocused (Gaussian 3), upscale blur 0.8; 24 static frames with Gaussian noise 1/255 that is either dynamic
(new per frame: sensor-like grain, stochastic render noise) or static (the same every frame: indistinguishable from
texture). Real shader, pixel path (spatial) vs temporal path, S 1.6, 60 fps. Luma noise gain over frames 16-23 =
RMS(out(noisy) - out(clean)) / RMS(noisy - clean), defocused and in-focus halves. usage: python _p21_tgrain.py out.json shader.fx"""
import json, struct, sys, tempfile
import numpy as np, torch
from pathlib import Path
from PIL import Image
from acuity_gpu import args_for, program
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import run_checked, runner_env
from _p18_consistency import RUNNER
from _p21_dof import gblur, luma

NF, S = 24, 1.6


def words(v): return b"".join(struct.pack("<f", float(a)) if isinstance(a, float) else struct.pack("<I", int(a)) for a in v)


def run(shader, x, temporal):
    n, _, h, w = x.shape
    ps, opts = program(w, h, False, temporal, temporal, 1, Path(shader).resolve(), 1)
    ctl = Controls(strength=S)
    with tempfile.TemporaryDirectory() as d:
        src, out, upd = Path(d) / "in.f32", Path(d) / "out.f32", Path(d) / "cb.bin"
        image_file(x, src)
        upd.write_bytes(b"".join(words(args_for(ctl, temporal, frame=t, ms=16.7)) for t in range(n)))
        opts.update(GPURUN_FLOAT_INPUT="1", GPURUN_FRAMES=str(n), GPURUN_CB_UPDATES=str(upd))
        run_checked([RUNNER, ps, src, w, h, out, *args_for(ctl, temporal, frame=0, ms=16.7)], env=runner_env(opts))
        return torch.from_numpy(np.fromfile(out, dtype="<f4").reshape(n, h, w, 4)).permute(0, 3, 1, 2)[:, :3].cuda()


def main(out, shader):
    import _p18_temporal as pt
    globals()["words"] = pt.words
    res = {}
    for i, f in enumerate(sorted(Path("ext/kodak").glob("*.png"))[:8]):
        img = torch.from_numpy(np.asarray(Image.open(f).convert("RGB"), dtype=np.float32) / 255).permute(2, 0, 1)[None].cuda()
        w = img.shape[3]; xs = torch.arange(w, device="cuda", dtype=torch.float32)
        m = (torch.sigmoid((xs - w / 2) / 6.0) if i % 2 == 0 else torch.sigmoid((w / 2 - xs) / 6.0)).view(1, 1, 1, w)
        clean = gblur(img * (1 - m) + gblur(img, 3.0) * m, 0.8).clamp(0, 1)
        g = torch.Generator(device="cuda").manual_seed(i)
        dyn = torch.randn((NF,) + clean.shape[1:], generator=g, device="cuda") / 255
        stat = dyn[:1].expand(NF, -1, -1, -1)
        band = (xs - w / 2).abs() > 32; dof = (m[0, 0, 0] >= 0.5) & band; foc = (m[0, 0, 0] < 0.5) & band
        seqc = clean.expand(NF, -1, -1, -1).contiguous()
        for temporal in (False, True):
            oc = run(shader, seqc, temporal)[16:]
            for kind, nz in (("dynamic", dyn), ("static", stat)):
                xn = (seqc + nz).clamp(0, 1)
                on = run(shader, xn, temporal)[16:]
                dn = (luma(xn[16:]) - luma(seqc[16:])); do = (luma(on) - luma(oc))
                for reg, msk in (("dof", dof), ("focus", foc)):
                    gval = float(do[..., msk].square().mean().sqrt() / dn[..., msk].square().mean().sqrt())
                    res.setdefault(f"{'T' if temporal else 'spatial'} {kind} {reg}", []).append(gval)
        print(f.name, {k: round(v[-1], 3) for k, v in res.items()}, flush=True)
    for k, v in res.items(): print(f"{k:24s} noise gain {np.mean(v):.3f}")
    Path(out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
