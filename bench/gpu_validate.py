"""Run the real Acuity.fx core (verbatim HLSL) on the GPU via D3D11 and compare against the torch mirror. Also times shaders at 4K."""
import os, re, subprocess, sys, numpy as np, torch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import make_sets, q8, DEV
from shader_ref import acuity_shader

HERE = os.path.dirname(os.path.abspath(__file__))
GPU = os.path.join(HERE, 'gpu')
EXE = os.path.join(GPU, 'gpurun.exe')
FX = os.path.join(HERE, 'reference', 'AcuityOriginal.fx')

WRAP = """Texture2D g_tex : register(t0);
SamplerState g_point : register(s0);
SamplerState g_linear : register(s1);
cbuffer CB : register(b0) { int Preset; float Strength; float Stability; float GrainThreshold; float Overshoot; float OvershootFloor; int DebugView; };
#define tex2Dfetch(s, p) g_tex.Load(int3(p, 0))
#define BUFFER_COLOR_SPACE %d
#define BUFFER_WIDTH %d
#define BUFFER_HEIGHT %d
#define ACUITY_FAST %d
%s
float4 main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target { return AcuityPS(pos, uv); }
"""


def build_wrapper(color_space=1, W=3840, H=2160, fast=0):
    src = open(FX).read()
    core = re.search(r'// \[acuity-core-begin\](.*)// \[acuity-core-end\]', src, re.S).group(1)
    p = os.path.join(GPU, f'acuity_cs{color_space}_{W}x{H}_f{fast}.hlsl')
    open(p, 'w').write(WRAP % (color_space, W, H, fast, core))
    return p


def run_gpu(hlsl, img, args, float_input=False):
    env = dict(os.environ, **({"GPURUN_FLOAT_INPUT": "1"} if float_input else {}))
    """img: (3,H,W) torch in [0,1]. Returns (3,H,W) float output from GPU."""
    _, H, W = img.shape
    rgba = torch.cat([img, torch.ones(1, H, W, device=img.device)], 0).permute(1, 2, 0).contiguous().cpu().numpy().astype(np.float32)
    fin, fout = os.path.join(GPU, 'in.f32'), os.path.join(GPU, 'out.f32')
    rgba.tofile(fin)
    r = subprocess.run([EXE, hlsl, fin, str(W), str(H), fout] + [str(a) for a in args], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise RuntimeError(r.stderr + r.stdout)
    out = np.fromfile(fout, dtype=np.float32).reshape(H, W, 4)
    return torch.from_numpy(out[..., :3]).permute(2, 0, 1).to(DEV)


def time_gpu(hlsl, args, W=3840, H=2160, iters=200):
    r = subprocess.run([EXE, hlsl, '--time', str(W), str(H), str(iters)] + [str(a) for a in args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr + r.stdout)
    return float(r.stdout.strip())


if __name__ == '__main__':
    sets = make_sets()
    imgs = [sets['blur0.6'][0][0], sets['up50_bicub'][0][3], sets['blur0.7_noise'][0][7], sets['sharp_src'][0][12]]
    g = torch.Generator(device=DEV).manual_seed(3)
    imgs.append(q8(torch.rand((3, 97, 131), generator=g, device=DEV)))  # random noise, odd size (edge clamping)
    imgs.append(q8(torch.zeros(3, 64, 64, device=DEV) + 0.5))           # flat field
    cfgs = [(1.0, 0.90, 0.015, 0), (2.5, 0.30, 0.2, 0), (0.4, 1.0, 0.0, 0), (3.0, 0.0, 0.5, 0), (1.0, 0.9, 0.015, 1)]
    worst = 0.0
    for ci, (st, sb, ov, dbg) in enumerate(cfgs):
      for fast in (0, 1):
        for ii, im in enumerate(imgs):
            hlsl = build_wrapper(1, im.shape[2], im.shape[1], fast)
            gpu = run_gpu(hlsl, im, [st, sb, ov, dbg])
            ref = acuity_shader(im.unsqueeze(0), st, sb, ov, dbg, fast=bool(fast))[0]
            d = (gpu - ref).abs()
            q = (torch.round(gpu * 255) != torch.round(ref * 255)).float().mean().item() * 100
            worst = max(worst, d.max().item())
            print(f"cfg{ci} fast{fast} img{ii} {tuple(im.shape)}: max|gpu-ref| {d.max().item():.2e} mean {d.mean().item():.2e} 8-bit mismatch {q:.4f}%")
    print(f"WORST max abs diff: {worst:.3e}  (1/255 = {1/255:.3e})")
