import os, subprocess, sys
from validate_gpu import build_core, build_reshade, EXE, GPU
from gpu_validate import time_gpu
import gpu_validate
os.environ['GPURUN_TEX1'] = 'zero'
cfg = ['i0', 1.0, 0.9, 0.0, 0.75, 0.015, 0.0, 'i0']
G = lambda f: os.path.join(GPU, f)
def med(h, W, H, a):
    x = sorted(time_gpu(h, a, W, H, iters=300) for _ in range(5)); return x[2]
for W, H in ((3840, 2160), (1920, 1080)):
    single = med(build_core(W, H, 0, 0, 'single'), W, H, cfg)
    sh = med(build_core(W, H, 0, 1, 'sharpen'), W, H, cfg)
    ap = med(build_core(W, H, 0, 1, 'apply'), W, H, cfg)
    st = med(build_core(W, H, 0, 1, 'store'), W, H, cfg)
    cfg0 = cfg[:]; cfg0[4] = 0.0
    sh0 = med(build_core(W, H, 0, 1, 'sharpen'), W, H, cfg0)
    cas = med(G('cas_load.hlsl'), W, H, [0.0, 1.0, 0, 'i0'])
    print(f"{W}x{H}: single-pass {single:.4f} | temporal total {sh + ap + st:.4f} (sharpen {sh:.4f} [{sh0:.4f} if slider=0], apply {ap:.4f}, store {st:.4f}) | CAS {cas:.4f} ms")
