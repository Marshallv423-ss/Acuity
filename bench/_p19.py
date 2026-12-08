"""P19 helpers (research/P19_RESEARCH.md): render Acuity variants natively through gpu/gpurun_p18.exe.
variant(**defines) -> a copy of bench/experimental/AcuityP19x.fx with prefixed #defines and its own file stem (never
share a stem between different sources: native_baselines.compile_fx caches by path and writes research/native/<stem>_...).
run(x, shader, path, S, ...) renders a frame sequence [n,3,h,w] (one launch, history persists) on the pixel ("ps"),
compute ("cs") or temporal ("t") path and returns [n,h,w,3] float32."""
import tempfile
from pathlib import Path
import numpy as np, torch
from acuity_gpu import args_for, program
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import run_checked, runner_env
from _p18_consistency import RUNNER, P16, P17
from _p18_temporal import words, MS

ROOT = Path(__file__).resolve().parent
P18 = ROOT / "baselines" / "AcuityP18.fx"
P19X = ROOT / "experimental" / "AcuityP19x.fx"
WORK = ROOT / "ext" / "p19work"


def variant(**defines):
    if not defines: return P19X
    WORK.mkdir(parents=True, exist_ok=True)
    tag = "_".join(f"{k}{v}" for k, v in sorted(defines.items())).replace(".", "p").replace("-", "m")
    out = WORK / f"AcuityP19x_{tag}.fx"
    text = "".join(f"#define {k} {v}\n" for k, v in sorted(defines.items())) + P19X.read_text(encoding="utf-8")
    if not out.exists() or out.read_text(encoding="utf-8") != text:
        out.write_text(text, encoding="utf-8", newline="")
    return out


def run(x, shader, path="t", S=0.8, stab=0.65, space=1, ctl=None, ms=MS):
    """x: [n,3,h,w] or [n,4,h,w] float tensor (cpu). path: 'ps' (pixel; n must be 1 unless frames are independent),
    'cs' (compute, no history) or 't' (temporal). Independent frames on ps/cs are run in one launch as well."""
    if x.shape[1] == 3: x = torch.cat((x, torch.ones_like(x[:, :1])), 1)
    n, _, h, w = x.shape
    compute, temporal = path in ("cs", "t"), path == "t"
    ps, opts = program(w, h, False, compute, temporal, space, Path(shader).resolve(), 1)
    ctl = ctl or Controls(strength=S, temporal=stab)
    with tempfile.TemporaryDirectory() as d:
        src, out, upd = Path(d) / "in.f32", Path(d) / "out.f32", Path(d) / "cb.bin"
        image_file(x.float(), src)
        opts["GPURUN_FLOAT_INPUT"] = "1"
        if n > 1:
            upd.write_bytes(b"".join(words(args_for(ctl, temporal, frame=t, ms=ms)) for t in range(n)))
            opts.update(GPURUN_FRAMES=str(n), GPURUN_CB_UPDATES=str(upd))
        run_checked([RUNNER, ps, src, w, h, out, *args_for(ctl, temporal, frame=0, ms=ms)], env=runner_env(opts))
        return np.fromfile(out, dtype="<f4").reshape(n, h, w, 4)[..., :3]


def frames8():
    """The 5 real 8-bit test frames of _equiv_gpu (FH6 FSR 4 dev crops, Dawnwalker DLSS crops), quantized."""
    from _equiv_gpu import frames
    return [(f.clamp(0, 1) * 255).round() / 255 for f in frames()]
