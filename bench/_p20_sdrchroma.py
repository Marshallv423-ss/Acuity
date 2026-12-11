"""P20 control for the HDR chroma decision: what P19's SDR chroma term does to the same colour-difference RMSE (crmse,
8-bit codes vs reference), LPIPS and DISTS on the _p20_hdr.py tiles. A = P19, B = P19 with the chroma term off.
usage: python _p20_sdrchroma.py out.json p19.fx nochroma.fx [sets...]"""
import json, sys
from pathlib import Path
import torch
import _p20_hdr as H

def main(out, sa, sb, sets):
    m = H.ImageMetrics("cuda", dists=True); res = json.load(open(out)) if Path(out).exists() else {}
    cd = lambda a: a - H.luma(a[None])[0]
    for split in sets:
        if split in res: continue
        acc, n = {}, 0
        for grp, x, ref in H.data(split):
            for i in range(min(x.shape[0], 4)):
                if n >= 24: break
                n += 1; xi, ri = x[i], ref[i]
                for S in (0.8, 1.6):
                    for k, sh in (("chroma", sa), ("nochroma", sb)):
                        y = H.q8(H.draw(xi, H.Controls(strength=S), compute=False, space=1, shader=Path(sh).resolve())[:3].clamp(0, 1)[None])[0]
                        sc = m.score(y[None], ri[None])
                        r = {"lpips": float(torch.as_tensor(sc["lpips"]).mean()), "dists": float(torch.as_tensor(sc["dists"]).mean()),
                             "crmse": float((cd(y) - cd(ri)).square().mean().sqrt()) * 255}
                        for kk, vv in r.items(): acc.setdefault(f"{k} S{S}", {}).setdefault(kk, []).append(vv)
            if n >= 24: break
        res[split] = {name: {k: sum(v) / len(v) for k, v in d.items()} for name, d in acc.items()}; res[split]["tiles"] = n
        print(split, n, {k: round(v["crmse"], 4) for k, v in res[split].items() if k != "tiles"}, flush=True)
        json.dump(res, open(out, "w"), indent=1)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:] or ["qrisp_train", "gameir_test", "arm_nss", "srgd_test", "fh6_dev", "dev"])
