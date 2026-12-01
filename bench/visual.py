"""Save zoomed side-by-side crops: visual.py <set> <img_idx> <y> <x> <size> <out.png> ; methods defined below."""
import sys, torch, numpy as np
from PIL import Image, ImageDraw
from common import *
from methods import *
from acuity import acuity
P = dict(A=3.052, B=1.122, Fr=-0.273, qc=0.903, q0=0.216, ov_rel=0.015)
M = {
 'input': lambda x: x,
 'Acuity': lambda x: acuity(x, P),
 'NIS 0.5': lambda x: nis(x, 0.5),
 'RCAS_dn 0': lambda x: rcas(x, 0.0, True),
 'CAS 0.5': lambda x: cas(x, 1.0, 0.5),
 'AdaptSharp 1': lambda x: adaptive_sharpen(x, 1.0),
}
def grid(setname, idx, y, x, s, out, z=3, methods=M):
    sets = make_sets()
    d, g = sets[setname]
    d, g = d[idx:idx+1], g[idx:idx+1]
    tiles = [('GT', g)] + [(n, q8(f(d))) for n, f in methods.items()]
    ims = []
    for n, t in tiles:
        a = (t[0, :, y:y+s, x:x+s].permute(1, 2, 0).cpu().numpy() * 255).round().astype(np.uint8)
        im = Image.fromarray(a).resize((s*z, s*z), Image.NEAREST)
        ImageDraw.Draw(im).text((4, 4), n, fill=(255, 0, 255))
        ims.append(im)
    cols = 4
    rows = (len(ims) + cols - 1) // cols
    W = Image.new('RGB', (cols*s*z + (cols-1)*4, rows*s*z + (rows-1)*4), (40, 40, 40))
    for i, im in enumerate(ims):
        W.paste(im, ((i % cols)*(s*z+4), (i//cols)*(s*z+4)))
    W.save(out)
if __name__ == '__main__':
    a = sys.argv[1:]
    grid(a[0], int(a[1]), int(a[2]), int(a[3]), int(a[4]), a[5])
