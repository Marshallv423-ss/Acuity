"""P20: GPU bit-exactness of the candidate against the research variants that produced the evidence.
Pixel path, spaces 1-4, S 0.8 / 2.0: candidate vs P19 (space 1) and vs the X_HDRCHROMA variant (spaces 2-4);
compute (ACUITY_COMPUTE=1) and temporal (22 frames, static + noise) vs the grow0 + apron-3 + HDR-chroma variant.
usage: python _p20_parity.py candidate.fx p19.fx variant.fx"""
import sys
from pathlib import Path
import torch, acuity_gpu
import _p20_hdr as H
from candidate_ref import Controls

def main(cand, p19, var):
    cand, p19, var = (Path(x).resolve() for x in (cand, p19, var))
    torch.manual_seed(1)
    img = (torch.rand(3, 256, 384, device="cuda") * 0.6 + 0.2)
    img = torch.nn.functional.interpolate(img[None], scale_factor=2, mode="bilinear")[0][:, :270, :480].contiguous()
    worst = 0.0
    for space in (1, 2, 3, 4):
        x = H.to_space(img, space) if space != 1 else img
        for S in (0.8, 2.0):
            c = H.draw(x, Controls(strength=S), compute=False, space=space, shader=cand)
            ref = H.draw(x, Controls(strength=S), compute=False, space=space, shader=p19 if space == 1 else var)
            d = float((c - ref).abs().max()); worst = max(worst, d)
            print(f"pixel space {space} S{S}: max |diff| {d:.3g}", flush=True)
    from _p18_consistency import RUNNER; acuity_gpu.RUNNER = RUNNER
    import _p18_temporal as pt
    fr = {t: img for t in range(8, 30)}
    for t in range(9, 30): fr[t] = (img + 0.004 * torch.randn_like(img)).clamp(0, 1)
    pt.FIRST = 8
    for temporal in (False, True):
        a = pt.run((cand, True, temporal, 0.65), fr, 0.8); b = pt.run((var, True, temporal, 0.65), fr, 0.8)
        d = max(float((a[t] - b[t]).abs().max()) for t in a); worst = max(worst, d)
        print(f"{'temporal' if temporal else 'compute'} SDR: max |diff| {d:.3g}", flush=True)
    print("WORST", worst)

if __name__ == "__main__":
    main(*sys.argv[1:4])
