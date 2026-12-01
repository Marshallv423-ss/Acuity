"""GPU validation of Acuity.fx against the torch mirror (shader_ref.py), two ways:
  (a) core extracted verbatim from Acuity.fx, compiled with D3DCompiler;
  (b) the whole effect compiled by ReShade's own compiler (reshadefxc, SM5 HLSL).
Covers the single-pass build (ACUITY_TEMPORAL=0) and each pass of the temporal build (Sharpen with a real
history texture, Apply, Store), both kernel modes, presets, optional controls, extreme values, debug view, odd sizes."""
import os, re, subprocess, numpy as np, torch
from common import make_sets, q8, DEV
from shader_ref import acuity_shader, acuity_delta, sharpen_pass, acuity_apply
import temporal_sim as T

HERE = os.path.dirname(os.path.abspath(__file__))
GPU = os.path.join(HERE, 'gpu'); EXE = os.path.join(GPU, 'gpurun.exe')
RFXC = os.path.join(HERE, 'build', 'reshadefxc.exe'); FX = os.path.join(HERE, 'reference', 'AcuityOriginal.fx')
ENTRY = {'single': 'AcuityPS', 'sharpen': 'AcuitySharpenPS', 'apply': 'AcuityApplyPS', 'store': 'AcuityStorePS'}

WRAP = """Texture2D AcuityBackBuffer_T : register(t0);
Texture2D AcuityCur_T : register(t1);
Texture2D AcuityHist_T : register(t2);
cbuffer CB : register(b0) { int Preset; float Strength; float Stability; float GrainThreshold; float TemporalStability; float Overshoot; float OvershootFloor; int DebugView; };
#define tex2Dfetch(s, p) s##_T.Load(int3(p, 0))
#define BUFFER_COLOR_SPACE 1
#define BUFFER_WIDTH %d
#define BUFFER_HEIGHT %d
#define ACUITY_FAST %d
#define ACUITY_TEMPORAL %d
%s
float4 main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target { return %s(pos, uv); }
"""


def build_core(W, H, fast, temporal, pas):
    core = re.search(r'// \[acuity-core-begin\](.*)// \[acuity-core-end\]', open(FX).read(), re.S).group(1)
    p = os.path.join(GPU, f'core_{pas}_{W}x{H}_f{fast}.hlsl')
    open(p, 'w').write(WRAP % (W, H, fast, temporal, core, ENTRY[pas]))
    return p


def build_reshade(W, H, fast, temporal, pas):
    out = os.path.join(GPU, f'rs_{pas}_{W}x{H}_f{fast}.hlsl')
    r = subprocess.run([RFXC, '--hlsl', '--shader-model', '50', '--width', str(W), '--height', str(H), '-D', f'ACUITY_FAST={fast}',
                        '-D', f'ACUITY_TEMPORAL={temporal}', '-Fo', out, FX], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    with open(out, 'a') as f:
        f.write(f'\nfloat4 main(float4 pos : SV_Position, float2 uv : TEXCOORD0) : SV_Target {{ return F__{ENTRY[pas]}(pos, uv); }}\n')
    return out


def to_rgba(t3):
    """(C,H,W) tensor with 1-4 channels -> float32 RGBA numpy."""
    C, H, W = t3.shape
    a = torch.zeros(4, H, W, device=t3.device); a[:C] = t3
    if C == 3: a[3] = 1.0
    return a.permute(1, 2, 0).contiguous().cpu().numpy().astype(np.float32)


def run(hlsl, img, args, tex1=None):
    _, H, W = img.shape
    fin, fout, f1 = (os.path.join(GPU, n) for n in ('v_in.f32', 'v_out.f32', 'v_tex1.f32'))
    to_rgba(img).tofile(fin)
    env = dict(os.environ)
    if tex1 is not None:
        to_rgba(tex1).tofile(f1); env['GPURUN_TEX1'] = f1
    r = subprocess.run([EXE, hlsl, fin, str(W), str(H), fout] + [str(a) for a in args], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise RuntimeError(r.stderr + r.stdout)
    return torch.from_numpy(np.fromfile(fout, dtype=np.float32).reshape(H, W, 4)).permute(2, 0, 1).to(DEV)


# (preset, strength, stability, grain, temporal, overshoot, floor, debug)
CFGS = [(0, 1.0, 0.90, 0.0, 0.75, 0.015, 0.0, 0), (0, 2.5, 0.30, 0.03, 1.0, 0.2, 0.02, 0), (0, 3.0, 0.0, 0.1, 0.5, 0.5, 0.1, 0),
        (0, 0.4, 1.0, 0.0, 0.0, 0.0, 0.0, 0), (0, 1.0, 0.9, 0.0, 0.75, 0.015, 0.0, 1)] + [(p, 1.0, 0.9, 0.0, 0.75, 0.015, 0.0, 0) for p in range(1, 6)]

if __name__ == '__main__':
    seqs = T.sequences()
    fr = seqs['static_jitter'][0]
    g = torch.Generator(device=DEV).manual_seed(5)
    pairs = [(fr[0][0], fr[1][0]), (fr[3][2], fr[4][2]), (q8(torch.rand((3, 97, 131), generator=g, device=DEV)), q8(torch.rand((3, 97, 131), generator=g, device=DEV)))]
    for label, builder in (('extracted core / D3DCompiler', build_core), ('ReShade compiler output', build_reshade)):
        worst = {'single': 0.0, 'sharpen': 0.0, 'apply': 0.0, 'store': 0.0}; n = 0
        for fast in (0, 1):
            for prev, cur in pairs:
                H, W = cur.shape[1:]
                hs = {k: builder(W, H, fast, 0 if k == 'single' else 1, k) for k in worst}
                for pr, st, sb, gr, tm, ov, fl, dbg in CFGS:
                    args = [f'i{pr}', st, sb, gr, tm, ov, fl, f'i{dbg}']
                    kw = dict(strength=st, stability=sb, overshoot=ov, fast=bool(fast), grain=gr, ov_abs=fl, preset=pr)
                    # single pass
                    ref = acuity_shader(cur.unsqueeze(0), debug=dbg, **kw)[0]
                    worst['single'] = max(worst['single'], (run(hs['single'], cur, args)[:3] - ref).abs().max().item())
                    # sharpen pass with real history from the previous frame
                    hist = sharpen_pass(prev.unsqueeze(0), (torch.zeros_like(prev[:1]).unsqueeze(0),) * 2, tm, **kw)
                    rc, rd = sharpen_pass(cur.unsqueeze(0), hist, tm, **kw)
                    o = run(hs['sharpen'], cur, args, tex1=torch.cat([hist[0][0], hist[1][0]], 0))
                    gc, gd = o[0:1].half().float(), o[1:2].half().float()     # GPU renders to RG16F in ReShade
                    worst['sharpen'] = max(worst['sharpen'], (gc - rc[0]).abs().max().item(), (gd - rd[0]).abs().max().item())
                    # apply pass reads the RG16F intermediate
                    o = run(hs['apply'], cur, args, tex1=torch.cat([rc[0], rd[0]], 0))
                    worst['apply'] = max(worst['apply'], (o[:3] - acuity_apply(cur.unsqueeze(0), rd, dbg)[0]).abs().max().item())
                    o = run(hs['store'], cur, args, tex1=torch.cat([rc[0], rd[0]], 0))
                    worst['store'] = max(worst['store'], (o[:2] - torch.cat([rc[0], rd[0]], 0)).abs().max().item())
                    n += 1
        print(f"{label:30s}: {n} configs x 4 passes | worst max |gpu - mirror|: " + ', '.join(f"{k} {v:.2e}" for k, v in worst.items()), flush=True)
