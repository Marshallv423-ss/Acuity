"""P21: GPU bit-exactness of the candidate. HQ pixel path (spaces 1-4, S 0.8 / 1.6 / 2.4), compute and temporal (22 frames,
static + noise, S 0.8 / 2.0) vs the research variant that produced the evidence (X_PEAKMODEL=1 X_TDSKIP=1); Fast and Lite
pixel path (space 1) vs P20, where the candidate must not change anything.
usage: python _p21_parity.py candidate.fx variant.fx p20.fx"""
import sys
from pathlib import Path
import torch, acuity_gpu
import _p20_hdr as H
from candidate_ref import Controls


def main(cand, var, p20):
    cand, var, p20 = (Path(x).resolve() for x in (cand, var, p20))
    torch.manual_seed(1)
    img = (torch.rand(3, 256, 384, device="cuda") * 0.6 + 0.2)
    img = torch.nn.functional.interpolate(img[None], scale_factor=2, mode="bilinear")[0][:, :270, :480].contiguous()
    worst = 0.0
    for space in (1, 2, 3, 4):
        x = H.to_space(img, space) if space != 1 else img
        for S in (0.8, 1.6, 2.4):
            c = H.draw(x, Controls(strength=S), compute=False, space=space, shader=cand)
            r = H.draw(x, Controls(strength=S), compute=False, space=space, shader=var)
            d = float((c - r).abs().max()); worst = max(worst, d)
            print(f"HQ pixel space {space} S{S}: max |diff| {d:.3g}", flush=True)
    for fast in (1, 2):
        for S in (0.8, 2.0):
            c = H.draw(img, Controls(strength=S), fast=fast, compute=False, shader=cand)
            r = H.draw(img, Controls(strength=S), fast=fast, compute=False, shader=p20)
            d = float((c - r).abs().max()); worst = max(worst, d)
            print(f"{'Fast' if fast == 1 else 'Lite'} pixel S{S} vs P20: max |diff| {d:.3g}", flush=True)
    from _p18_consistency import RUNNER; acuity_gpu.RUNNER = RUNNER
    import _p18_temporal as pt
    fr = {t: img for t in range(8, 30)}
    for t in range(9, 30): fr[t] = (img + 0.004 * torch.randn_like(img)).clamp(0, 1)
    pt.FIRST = 8
    for temporal in (False, True):
        for S in (0.8, 2.0):
            a = pt.run((cand, True, temporal, 0.65), fr, S); b = pt.run((var, True, temporal, 0.65), fr, S)
            d = max(float((a[t] - b[t]).abs().max()) for t in a); worst = max(worst, d)
            print(f"{'temporal' if temporal else 'compute'} SDR S{S}: max |diff| {d:.3g}", flush=True)
    print("WORST", worst)


if __name__ == "__main__":
    main(*sys.argv[1:4])
