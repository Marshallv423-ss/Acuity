"""Phase 3 (Claude): HUD stress test. A sharp native-resolution HUD (text, bars, frames) is composited over
degraded content, as games do after upscaling. Truth = HUD over the sharp image. Reports metrics outside the
HUD mask (does the HUD pull the estimate?) and inside it (is the HUD left alone?). Independent set only."""
import cv2, numpy as np, torch, sys
import indep_data
from candidate_ref import Controls, spatial
from global_strength import make_map, make_grid
from restoration_metrics import ImageMetrics
from common import q8


def hud(n, size=256, seed=5):
    rng = np.random.default_rng(seed)
    col = np.zeros((n, size, size, 3), np.float32); a = np.zeros((n, size, size, 1), np.float32)
    for i in range(n):
        panel = np.zeros((size, size), np.uint8); ink = np.zeros((size, size), np.uint8); frame = np.zeros((size, size), np.uint8)
        cv2.rectangle(panel, (0, 206), (255, 255), 255, -1)
        for k in range(3):
            cv2.putText(ink, f"HP {rng.integers(10, 999)}  AMMO {rng.integers(1, 99)}", (6, 216 + 13 * k), cv2.FONT_HERSHEY_PLAIN, 0.8, 255, 1, cv2.LINE_8)
        cv2.putText(ink, "OBJECTIVE", (6, 16), cv2.FONT_HERSHEY_PLAIN, 0.9, 255, 1)
        cv2.rectangle(frame, (196, 6), (250, 60), 255, 1)
        p, t, f = (v[..., None].astype(np.float32) / 255 for v in (panel, ink, frame))
        a[i] = np.maximum(np.maximum(0.6 * p, t), f)
        col[i] = t * 1.0 + f * np.array([0.9, 0.8, 0.2], np.float32)  # panel colour is black
        col[i] = col[i] / np.maximum(a[i], 1e-6)
    t = lambda v: torch.from_numpy(v).permute(0, 3, 1, 2).cuda()
    return t(col).clamp(0, 1), t(a)


def main():
    ids, truth, inputs = indep_data.datasets()
    col, alpha = hud(len(truth))
    comp = lambda x: q8(x * (1 - alpha) + col * alpha)
    gt = comp(truth)
    inside = (torch.nn.functional.max_pool2d(alpha, 5, 1, 2) > 0).float()
    m = ImageMetrics("cuda", dists=False)
    from eval_adaptive import tier
    cands = {"HQ fixed": tier(False, False), "A frame": make_map(4, .45, .5, 2.5, None),
             "HQ adaptive (shipped)": tier(False, True)}
    print(f"{'variant':24s}" + "".join(f"{k:>30s}" for k in cands) + "   (lpips | rmse outside HUD x1000 | rmse inside x1000)")
    for fam, name, x in inputs:
        if fam not in ("sharp", "blur", "upscale"):
            continue
        x = comp(x.cuda())
        row = []
        for k, fn in cands.items():
            with torch.no_grad():
                o = q8(fn(x))
            lp = sum(m.score(o, gt)["lpips"]) / len(o)
            err = (o - gt).square().mean(1, keepdim=True)
            out_r = 1000 * ((err * (1 - inside)).sum() / (1 - inside).sum()).sqrt().item()
            in_r = 1000 * ((err * inside).sum() / inside.sum()).sqrt().item()
            row.append(f"{lp:8.4f} | {out_r:6.2f} | {in_r:6.2f}")
        print(f"{fam + '/' + name:24s}" + "".join(f"{r:>30s}" for r in row))


if __name__ == "__main__":
    main()
