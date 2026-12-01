import os, subprocess, torch
from gpu_validate import *
from common import make_sets
im = make_sets()['blur0.6'][0][5]
sdr = run_gpu(build_wrapper(1, im.shape[2], im.shape[1], 0), im, [1.0, 0.9, 0.015, 0])
# scRGB: feed linear light scaled to 200 nits (2.5 in scRGB units); compare re-encoded result with SDR output
lin = im.clamp(0, 1) ** 2.2 * 2.5
out2 = run_gpu(build_wrapper(2, im.shape[2], im.shape[1], 0), lin, [1.0, 0.9, 0.015, 0], float_input=True)
enc = (out2.clamp(min=0) / 2.5) ** (1 / 2.2)
print(f"scRGB: finite={torch.isfinite(out2).all().item()} min={out2.min().item():.4f} max={out2.max().item():.3f} "
      f"| mean|enc(out)-SDR out| {(enc - sdr).abs().mean().item():.4f}  vs mean|SDR out - in| {(sdr - im).abs().mean().item():.4f}")
flat = torch.zeros(3, 32, 32, device=im.device) + torch.tensor([0.3, -0.02, 1.4], device=im.device).view(3, 1, 1)
o = run_gpu(build_wrapper(2, 32, 32, 0), flat, [3.0, 0.0, 0.5, 0], float_input=True)
print(f"scRGB flat wide-gamut (negative G) unchanged: max diff {(o - flat).abs().max().item():.2e}")
out3 = run_gpu(build_wrapper(3, im.shape[2], im.shape[1], 0), im, [1.0, 0.9, 0.015, 0])
print(f"PQ: finite={torch.isfinite(out3).all().item()} mean|PQ out - SDR out| {(out3 - sdr).abs().mean().item():.4f}")
# SM3 (D3D9) compile check, mirroring ReShade's tex2Dfetch emulation
core = open(build_wrapper(1, 1920, 1080, 0)).read().split('#define ACUITY_FAST 0', 1)[1].split('float4 main(')[0]
sm3 = ("sampler2D g_s : register(s0);\nfloat Strength; float Stability; float Overshoot; int DebugView;\n"
       "#define tex2Dfetch(s, p) tex2Dlod(g_s, float4(((p) + 0.5) * float2(1.0 / BUFFER_WIDTH, 1.0 / BUFFER_HEIGHT), 0, 0))\n"
       "#define BUFFER_COLOR_SPACE 1\n#define BUFFER_WIDTH 1920\n#define BUFFER_HEIGHT 1080\n#define ACUITY_FAST %d\n%s\n"
       "float4 main(float2 vpos : VPOS, float2 uv : TEXCOORD0) : COLOR { return AcuityPS(float4(vpos + 0.5, 0, 1), uv); }\n")
FXC = r"C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\fxc.exe"
for fast in (0, 1):
    p = os.path.join(GPU, f'acuity_sm3_f{fast}.hlsl'); open(p, 'w').write(sm3 % (fast, core))
    r = subprocess.run([FXC, '/nologo', '/T', 'ps_3_0', '/O3', '/E', 'main', p, '/Fc', p + '.asm'], capture_output=True, text=True)
    slots = [l for l in open(p + '.asm').read().splitlines() if 'instruction slots' in l] if r.returncode == 0 else []
    print(f"ps_3_0 fast={fast}: {'OK' if r.returncode == 0 else 'FAIL'} {slots} {r.stderr.strip()[:400]}")
