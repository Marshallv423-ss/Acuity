"""M3 (Tier 1 information test, pre-registered in research/P17_RESEARCH.md): would the game's own motion vectors (a ReShade
add-on) make multi-frame fusion worth building, compared with flow estimated from the output frames (M1)?
QRISP training scenes (development data). Input kinds: `taau` (arm_data TAAU output) and `spatial` (unjittered 540p,
bicubic x2, sRGB, 8-bit). Frame 29 is scored; frames 27-28 are fused into it with M1's weighting under three alignments:
dis (DIS flow + forward-backward check), mv (engine motion vectors, chained), mv_clamp (mv + 3x3 min/max clamp).
usage: python _p17m3_engine_mv.py out.json"""
import json, sys
import numpy as np, torch, cv2
import torch.nn.functional as F
import ng_proto as ng
import qrisp_train_data as qt
from qrisp_train_data import _png, _paths, _mv, _jit, _srgb_dec, _srgb_enc, SPLITS, GROUPS, N_SEG, LAST
from arm_data import SIGMA, ALPHA0, ALPHA1
from fh6_data import phase_shift, fourier_shift, _blur
from srgd_data import TILES, M, T
from _p9_pareto import spec_power
from methods import luma
from common import q8
from restoration_metrics import ImageMetrics
from pathlib import Path

N, TAU, FB = 2, 0.015, 0.5
GRID = (0.0, 0.3, 0.5, 0.8, 1.1, 1.5, 2.0, 2.6, 3.2)
TARGETS = (1.0, 1.15, 1.25)
VARIANTS = ("dis", "mv", "mv_clamp")
DIS = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
DEV = "cuda"
LW = torch.tensor([0.2126, 0.7152, 0.0722], device=DEV).view(3, 1, 1)


def lum(t): return (t[:3] * LW).sum(0, keepdim=True)


def gray(t): return (255 * lum(t)[0]).round().clamp(0, 255).byte().cpu().numpy()


def taau_frames(scene, seg, cal, keep):
    """qrisp_train_data.taau_segment, keeping the display output of frames >= LAST - keep + 1 (identical arithmetic)."""
    mvc, jc = cal["mv"], cal["jitter"]
    c0 = _png(_paths(scene, seg, 0)["c"]); h, w = c0.shape[-2:]; H, W = 2 * h, 2 * w
    yy, xx = torch.meshgrid(torch.arange(H, device=DEV, dtype=torch.float32), torch.arange(W, device=DEV, dtype=torch.float32), indexing="ij")
    px, py = xx + 0.5, yy + 0.5; li, lj = (yy // 2).long(), (xx // 2).long()
    hist, outs = None, {}
    for t in range(LAST + 1):
        p = _paths(scene, seg, t)
        c = _srgb_dec(_png(p["c"]).to(DEV)); jx, jy = _jit(p["cam"]); ox, oy = -jc["kx"] * jx, -jc["ky"] * jy
        num = torch.zeros(3, H, W, device=DEV); den = torch.zeros(H, W, device=DEV); q = torch.zeros(H, W, device=DEV)
        lo = torch.full((3, H, W), 1e9, device=DEV); hi = torch.full((3, H, W), -1e9, device=DEV)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                i, j = (li + di).clamp(0, h - 1), (lj + dj).clamp(0, w - 1)
                sx, sy = (j.float() + 0.5 + ox) * 2, (i.float() + 0.5 + oy) * 2
                wgt = torch.exp(-((px - sx) ** 2 + (py - sy) ** 2) / (2 * SIGMA * SIGMA)); v = c[:, i, j]
                num += wgt * v; den += wgt; q = torch.maximum(q, wgt); lo = torch.minimum(lo, v); hi = torch.maximum(hi, v)
        cur = num / den.clamp_min(1e-8)
        if hist is None: out = cur
        else:
            my, mx = mv_hr(scene, seg, t, cal, H, W)
            g = torch.stack(((px - mx) / W * 2 - 1, (py - my) / H * 2 - 1), -1)[None]
            rep = F.grid_sample(hist[None], g, mode="bicubic", padding_mode="border", align_corners=False)[0]
            rep = torch.minimum(torch.maximum(rep, lo), hi)
            out = rep + (ALPHA0 + ALPHA1 * q).clamp(0, 1) * (cur - rep)
        hist = out
        if t > LAST - keep: outs[t] = (_srgb_enc(out.clamp(0, 1)) * 255).round() / 255
    return outs


def mv_hr(scene, seg, t, cal, H, W):
    """Engine motion of frame t in 1080p pixels (my, mx): the pixel p of frame t came from p - m in frame t-1."""
    mvc = cal["mv"]; vy, vx = _mv(_paths(scene, seg, t)["mv"])[::-1] if mvc["swap"] else _mv(_paths(scene, seg, t)["mv"])
    up = lambda v: F.interpolate(v[None, None].to(DEV), size=(H, W), mode="bilinear", align_corners=False)[0, 0]
    return mvc["sy"] * mvc["scale"] * up(vy) * H, mvc["sx"] * mvc["scale"] * up(vx) * W


def spatial_frames(scene, seg, keep):
    out = {}
    for t in range(LAST - keep + 1, LAST + 1):
        u = _png(_paths(scene, seg, t)["u"]).to(DEV)[None]
        out[t] = (F.interpolate(u, scale_factor=2, mode="bicubic", align_corners=False)[0].clamp(0, 1) * 255).round() / 255
    return out


def sample(img, X, Y):
    H, W = img.shape[-2:]
    g = torch.stack(((X + 0.5) / W * 2 - 1, (Y + 0.5) / H * 2 - 1), -1)[None]
    return F.grid_sample(img[None], g, mode="bicubic", padding_mode="border", align_corners=False)[0]


def minmax3(x):
    return -F.max_pool2d(-x[None], 3, 1, 1)[0], F.max_pool2d(x[None], 3, 1, 1)[0]


def fuse(frames, scene, seg, cal, variant):
    cur = frames[LAST]; H, W = cur.shape[-2:]; lc = lum(cur)
    yy, xx = torch.meshgrid(torch.arange(H, device=DEV, dtype=torch.float32), torch.arange(W, device=DEV, dtype=torch.float32), indexing="ij")
    acc, wsum = cur.clone(), torch.ones_like(lc)
    lo, hi = minmax3(cur)
    X, Y = xx.clone(), yy.clone()  # chained engine-motion position in frame t - k
    for k in range(1, N + 1):
        prev = frames[LAST - k]
        if variant == "dis":
            gc, gp = gray(cur), gray(prev)
            f_cp = DIS.calc(gc, gp, None); f_pc = DIS.calc(gp, gc, None)
            fx, fy = torch.from_numpy(f_cp[..., 0]).to(DEV), torch.from_numpy(f_cp[..., 1]).to(DEV)
            wp = sample(prev, xx + fx, yy + fy).clamp(0, 1)
            back = sample(torch.from_numpy(f_pc).permute(2, 0, 1).to(DEV), xx + fx, yy + fy)
            ok = (((fx + back[0]) ** 2 + (fy + back[1]) ** 2).sqrt() < FB).float()[None]
        else:
            my, mx = mv_hr(scene, seg, LAST - k + 1, cal, H, W)
            m = sample(torch.stack((my, mx)), X, Y)  # motion of frame t-k+1 at the chained position
            X, Y = X - m[1], Y - m[0]
            wp = sample(prev, X, Y).clamp(0, 1)
            if variant == "mv_clamp": wp = torch.minimum(torch.maximum(wp, lo), hi)
            ok = ((X >= 0) & (X <= W - 1) & (Y >= 0) & (Y <= H - 1)).float()[None]
        w = ok * torch.exp(-((lum(wp) - lc).abs() / TAU) ** 2)
        acc += w * wp; wsum += w
    return acc / wsum


def tiles():
    for split in ("qrisp_train", "qrisp_train2"):
        scenes, calf = SPLITS[split]
        cal = json.load(open(Path(__file__).parent / "research" / calf))
        dup = qt.duplicates(split) if split != "qrisp_train" else {}
        for scene in scenes:
            if split != "qrisp_train":
                j = cal[scene]["jitter"]
                if not (0.35 <= abs(j["kx_phase"]) <= 0.75 and 0.35 <= abs(j["ky_phase"]) <= 0.75): continue
            segs = [g for g in qt.segments(scene) if g not in dup.get(scene, {})]
            if not segs: continue
            picks = sorted({segs[int(round(i * (len(segs) - 1) / max(N_SEG - 1, 1)))] for i in range(N_SEG)})
            for kind in ("taau", "spatial"):
                xs, rs, fz = [], [], {v: [] for v in VARIANTS}
                for seg in picks:
                    fr = taau_frames(scene, seg, cal[scene], N + 1) if kind == "taau" else spatial_frames(scene, seg, N + 1)
                    fu = {v: fuse(fr, scene, seg, cal[scene], v).cpu() for v in VARIANTS}
                    d, r = fr[LAST].cpu(), _png(_paths(scene, seg, LAST)["ref"])
                    for x, y in TILES:
                        sl = (slice(None), slice(y - M, y + T + M), slice(x - M, x + T + M))
                        td, tr = d[sl], r[sl]
                        dy, dx = phase_shift(td, tr); tr = fourier_shift(tr, -dy, -dx).clamp(0, 1)
                        lp = 255 * float((_blur(td[None]) - _blur(tr[None]))[..., M:-M, M:-M].square().mean().sqrt())
                        if abs(dy) <= 1 and abs(dx) <= 1 and lp <= 6:
                            c = (slice(None), slice(M, -M), slice(M, -M))
                            xs.append(td[c]); rs.append(tr[c])
                            for v in VARIANTS: fz[v].append(fu[v][sl][c])
                if xs: yield scene, kind, torch.stack(xs), {v: torch.stack(fz[v]) for v in VARIANTS}, torch.stack(rs)


def gmid(x, y):
    lx, ly = luma(x[:, :3])[:, 0], luma(y[:, :3])[:, 0]
    return (spec_power(ly, .1, .3) / spec_power(lx, .1, .3)).sqrt()


def band(y): l = luma(y[:, :3]); return ng.gblur(l, 0.6) - ng.gblur(l, 2.0)


def score(im, x, src, ref):
    g = [float(gmid(x, q8(ng.p15(S)(src)[:, :3].clamp(0, 1)) if S else src).mean()) for S in GRID]
    out = {}
    for t in TARGETS:
        if t < min(g) or t > max(g): out[t] = None; continue
        S = float(np.interp(t, g, GRID)); y = q8(ng.p15(S)(src)[:, :3].clamp(0, 1)) if S > 1e-6 else q8(src)
        out[t] = {"S": S, "lpips": float(torch.as_tensor(im.score(y, ref)["lpips"]).float().mean()),
                  "detail_rmse": float(255 * (band(y) - band(ref)).square().mean().sqrt())}
    return out


@torch.inference_mode()
def main(out):
    im = ImageMetrics("cuda", dists=False); res = {}
    for scene, kind, x, fz, ref in tiles():
        x, ref = x.cuda(), ref.cuda()
        single = score(im, x, x, ref); row = {"scene": scene, "kind": kind, "tiles": x.shape[0], "single": single}
        for v in VARIANTS:
            sc = score(im, x, fz[v].cuda(), ref); row[v] = sc
            row[f"rel {v}"] = {str(t): {"lpips_pct": 100 * (sc[t]["lpips"] / single[t]["lpips"] - 1), "d_detail": sc[t]["detail_rmse"] - single[t]["detail_rmse"]}
                               for t in TARGETS if sc[t] and single[t]}
        res[f"{kind}/{scene}"] = row
        print(kind, scene, x.shape[0], " | ".join(f"{v} " + " ".join(f"{r['lpips_pct']:+.2f}" for r in row[f"rel {v}"].values()) for v in VARIANTS), flush=True)
        json.dump(res, open(out, "w"), indent=1, default=str)
    summ = {}
    for kind in ("taau", "spatial"):
        for v in VARIANTS:
            for t in map(str, TARGETS):
                grp = {}
                for r in res.values():
                    if r["kind"] == kind and t in r[f"rel {v}"]: grp.setdefault(GROUPS.get(r["scene"], r["scene"]), []).append(r[f"rel {v}"][t])
                if grp:
                    summ[f"{kind} {v} {t}"] = {"lpips_pct": float(np.mean([np.mean([e["lpips_pct"] for e in g]) for g in grp.values()])),
                                               "d_detail": float(np.mean([np.mean([e["d_detail"] for e in g]) for g in grp.values()])), "groups": len(grp)}
                    print(f"{kind:8s} {v:9s} g_mid {t}: {summ[f'{kind} {v} {t}']['lpips_pct']:+.2f}% det {summ[f'{kind} {v} {t}']['d_detail']:+.3f} ({len(grp)} groups)")
    json.dump({"N": N, "TAU": TAU, "FB": FB, "families": res, "summary": summ}, open(out, "w"), indent=1, default=str)


if __name__ == "__main__":
    main(sys.argv[1])
