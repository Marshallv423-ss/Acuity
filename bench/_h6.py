"""H6 oracle: temporal predictability with the TRUE motion as an aliasing discriminator.
cue = local HF energy of the residual between the current frame and the previous frame warped (bicubic) by the true
motion, relative to the current HF energy. Protection is relaxed where the HF is predictable:
scale = 1 - gamma * c, with c = E_cur^2 / (E_cur^2 + k * E_res^2). Spatial HQ/Lite, per scenario, frame metrics vs truth.
-> research/claude_h6_oracle.json"""
import json, sys
import torch, torch.nn.functional as F
import candidate_ref as cr
from candidate_ref import Controls, spatial
from common import gauss_blur, q8
from methods import luma
from temporal_data import make_sequence
from restoration_metrics import ImageMetrics

def hf(y):
    return y - gauss_blur(y, 1.0)

def cue(cur, prev, warp, k=4.0):
    yc, yp = luma(cur), luma(prev)
    pred = F.grid_sample(yp, warp, mode="bicubic", padding_mode="border", align_corners=False)
    ec = gauss_blur(hf(yc).square(), 2.0)
    er = gauss_blur((hf(yc) - hf(pred)).square(), 2.0)
    return ec / (ec + k * er + 1e-8)

def main():
    scen = ("pan_slow", "pan_fast", "jitter", "render_noise", "foliage", "thin_geometry", "specular_shadow")
    metrics = ImageMetrics("cuda", dists=False)
    gammas = (0.0, 0.3, 0.6, 1.0)
    out = {}
    for name in scen:
        seq = make_sequence(name, "val", 60, count=3, size=192)
        res = {}
        for tier, fast in (("HQ", False), ("Lite", 2)):
            for g in gammas:
                rows = []
                for t in range(1, len(seq.frames)):
                    cur, prev = seq.frames[t], seq.frames[t - 1]
                    c = cue(cur, prev, seq.warp_previous[t]) * seq.valid[t].float()
                    cr.PROT_MAP = (1 - g * c) if g else None
                    try:
                        o = q8(spatial(cur, Controls(), fast))
                    finally:
                        cr.PROT_MAP = None
                    sc = metrics.score(o, seq.truth[t])
                    rows.append({k: float(torch.as_tensor(sc[k]).float().mean()) for k in ("lpips", "detail_rmse", "low_detail_rmse")})
                res[f"{tier} g{g}"] = {k: sum(r[k] for r in rows) / len(rows) for k in rows[0]}
                cmean = float(c.mean())
        inp = []
        for t in range(1, len(seq.frames)):
            sc = metrics.score(seq.frames[t], seq.truth[t]); inp.append(float(torch.as_tensor(sc["detail_rmse"]).mean()))
        out[name] = res
        print(f"== {name} (input detail {sum(inp)/len(inp):.2f}; mean cue last frame {cmean:.2f})")
        for k, v in res.items():
            print(f"   {k:9s} lpips {v['lpips']:.4f} detail {v['detail_rmse']:6.2f} low {v['low_detail_rmse']:5.2f}")
    json.dump(out, open("research/claude_h6_oracle.json", "w"), indent=1)

if __name__ == "__main__":
    main()
