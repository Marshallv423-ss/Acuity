"""GPU validation of Acuity.fx against the torch mirror, two ways:
  (a) core extracted verbatim from Acuity.fx, compiled with D3DCompiler;
  (b) full Acuity.fx compiled by ReShade's own compiler (reshadefxc, SM5 HLSL).
Covers both modes, all presets, the optional controls, extreme settings, debug view and odd sizes."""
import os, subprocess, torch
from gpu_validate import run_gpu, build_wrapper, GPU
from common import make_sets, q8, DEV
from shader_ref import acuity_shader

HERE = os.path.dirname(os.path.abspath(__file__))
RFXC = os.path.join(HERE, 'build', 'reshadefxc.exe')
FX = os.path.join(HERE, 'reference', 'AcuityOriginal.fx')


def reshade_hlsl(W, H, fast):
    out = os.path.join(GPU, f'reshade_sm50_{W}x{H}_f{fast}.hlsl')
    r = subprocess.run([RFXC, '--hlsl', '--shader-model', '50', '--width', str(W), '--height', str(H),
                        '-D', f'ACUITY_FAST={fast}', '-Fo', out, FX], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    with open(out, 'a') as f:
        f.write('\nfloat4 main(float4 pos : SV_Position, float2 uv : TEXCOORD0) : SV_Target { return F__AcuityPS(pos, uv); }\n')
    return out


# (preset, strength, stability, grain, overshoot, floor, debug)
CFGS = [(0, 1.0, 0.90, 0.0, 0.015, 0.0, 0), (0, 2.5, 0.30, 0.03, 0.2, 0.02, 0), (0, 3.0, 0.0, 0.1, 0.5, 0.1, 0),
        (0, 0.4, 1.0, 0.0, 0.0, 0.0, 0), (0, 1.0, 0.9, 0.0, 0.015, 0.0, 1)] + [(p, 1.0, 0.9, 0.0, 0.015, 0.0, 0) for p in range(1, 6)]

if __name__ == '__main__':
    sets = make_sets()
    g = torch.Generator(device=DEV).manual_seed(5)
    imgs = [sets['blur0.6'][0][0], sets['up50_bicub'][0][3], sets['blur0.7_noise'][0][7], sets['sharp_src'][0][12],
            q8(torch.rand((3, 97, 131), generator=g, device=DEV)), q8(torch.zeros(3, 64, 64, device=DEV) + 0.5)]
    for label, builder in (('core via D3DCompiler', lambda W, H, f: build_wrapper(1, W, H, f)), ('ReShade compiler', reshade_hlsl)):
        worst, n = 0.0, 0
        for fast in (0, 1):
            for im in imgs:
                h = builder(im.shape[2], im.shape[1], fast)
                for pr, st, sb, gr, ov, fl, dbg in CFGS:
                    gpu = run_gpu(h, im, [f'i{pr}', st, sb, gr, ov, fl, f'i{dbg}'])
                    ref = acuity_shader(im.unsqueeze(0), st, sb, ov, dbg, fast=bool(fast), grain=gr, ov_abs=fl, preset=pr)[0]
                    worst = max(worst, (gpu - ref).abs().max().item()); n += 1
        print(f"{label:22s}: {n} cases, worst max |gpu - mirror| = {worst:.3e}", flush=True)
