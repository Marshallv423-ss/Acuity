"""End-to-end: Acuity.fx -> ReShade's own compiler (reshadefxc, SM5 HLSL) -> D3D11 on GPU, vs torch mirror."""
import os, subprocess, torch
from gpu_validate import run_gpu, GPU
from common import make_sets, q8, DEV
from shader_ref import acuity_shader
RFXC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build', 'reshadefxc.exe')
FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'reference', 'AcuityOriginal.fx')

def reshade_hlsl(W, H, fast):
    out = os.path.join(GPU, f'reshade_sm50_{W}x{H}_f{fast}.hlsl')
    r = subprocess.run([RFXC, '--hlsl', '--shader-model', '50', '--width', str(W), '--height', str(H), '-D', f'ACUITY_FAST={fast}', '-Fo', out, FX], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    with open(out, 'a') as f:
        f.write('\nfloat4 main(float4 pos : SV_Position, float2 uv : TEXCOORD0) : SV_Target { return F__AcuityPS(pos, uv); }\n')
    return out

sets = make_sets()
g = torch.Generator(device=DEV).manual_seed(5)
imgs = [sets['blur0.6'][0][0], sets['up50_bicub'][0][3], sets['blur0.7_noise'][0][7], sets['sharp_src'][0][12], q8(torch.rand((3, 97, 131), generator=g, device=DEV))]
cfgs = [(1.0, 0.90, 0.015, 0), (2.5, 0.30, 0.2, 0), (3.0, 0.0, 0.5, 0), (1.0, 0.9, 0.015, 1)]
worst, n = 0.0, 0
for fast in (0, 1):
    for im in imgs:
        h = reshade_hlsl(im.shape[2], im.shape[1], fast)
        for st, sb, ov, dbg in cfgs:
            d = (run_gpu(h, im, [st, sb, ov, dbg]) - acuity_shader(im.unsqueeze(0), st, sb, ov, dbg, fast=bool(fast))[0]).abs().max().item()
            worst = max(worst, d); n += 1
print(f"{n} cases (ReShade-compiled HLSL on GPU vs mirror): worst max abs diff {worst:.3e}")
