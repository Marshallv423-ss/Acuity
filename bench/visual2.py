import sys, numpy as np, torch
from PIL import Image, ImageDraw
from common import *
from methods import *
from shader_ref import acuity_shader
M = [('GT', None), ('input', lambda x: x), ('Acuity 1.0', lambda x: acuity_shader(x)), ('NIS 0.5', lambda x: nis(x, 0.5)),
     ('CAS.fx default', lambda x: cas(x, 0.0, 1.0)), ('RCAS 0.2', lambda x: rcas(x, 0.2)), ('AdaptiveSharpen 1', lambda x: adaptive_sharpen(x, 1.0)), ('LumaSharpen .65', lambda x: lumasharpen(x, 0.65))]
def grid(src, setname, idx, y, x, s, out, z=4):
    d, g = make_sets(src=src)[setname]
    d, g = d[idx:idx+1], g[idx:idx+1]
    ims = []
    for n, f in M:
        t = g if f is None else q8(f(d))
        a = (t[0, :, y:y+s, x:x+s].permute(1, 2, 0).cpu().numpy() * 255).round().astype(np.uint8)
        im = Image.fromarray(a).resize((s*z, s*z), Image.NEAREST)
        dr = ImageDraw.Draw(im); dr.rectangle((0, 0, 7*len(n)+6, 13), fill=(0, 0, 0)); dr.text((3, 1), n, fill=(255, 255, 0))
        ims.append(im)
    W = Image.new('RGB', (4*s*z + 12, 2*s*z + 4), (40, 40, 40))
    for i, im in enumerate(ims):
        W.paste(im, ((i % 4)*(s*z+4), (i//4)*(s*z+4)))
    W.save(out)
grid('urban', 'up67_bilin', 2, 60, 150, 64, 'vis/urban_up67.png')
grid('kodak', 'blur0.6', 12, 100, 170, 64, 'vis/kodak_b06.png')
grid('urban', 'sharp_src', 6, 80, 120, 64, 'vis/urban_sharp.png')
