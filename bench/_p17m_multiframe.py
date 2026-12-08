"""M1 (new method class, Tier 1 information test; QRISP = development data): does causal multi-frame fusion of the
upscaler output, aligned with optical flow estimated from the input frames only (no engine motion vectors, no
reference), give P16 more genuine detail to work with than the single frame?

Per QRISP evaluation frame (qrisp_data.picks) and upscaler: the N previous frames of the same segment are aligned to the
current one with DIS optical flow (OpenCV, current -> previous, bicubic remap). A pixel of a previous frame counts only if
the forward-backward flow error is < FB px; its weight is exp(-(|luma diff| / TAU)^2). Fused = (cur + sum w_i warp_i) /
(1 + sum w_i). Tiles, reference alignment and acceptance are qrisp_data's (the shift is measured on the current frame).
At matched g_mid (output mid-band power vs the single input frame; targets 1.0, 1.15, 1.25):
P16(single) vs P16(fused), per family relative LPIPS and detail RMSE (codes, band-pass 0.1-0.5 c/px vs reference).
usage: python _p17m_multiframe.py out.json [N] [TAU] [FB] [flow|bilat]"""
import json, sys
import numpy as np, torch, cv2
import ng_proto as ng
import qrisp_data as qd
from fh6_data import phase_shift, fourier_shift, _blur
from srgd_data import _img, TILES, M, T
from _p9_pareto import spec_power
from methods import luma
from common import q8
from restoration_metrics import ImageMetrics

N = int(sys.argv[2]) if len(sys.argv) > 2 else 4
TAU = float(sys.argv[3]) if len(sys.argv) > 3 else 0.03
FB = float(sys.argv[4]) if len(sys.argv) > 4 else 0.5
MODE = sys.argv[5] if len(sys.argv) > 5 else "flow"  # "global": one phase-correlation translation per frame; "bilat": single-frame control, bilateral (d 5, sigma_color TAU, sigma_space 1) instead of fusion
GRID = (0.0, 0.3, 0.5, 0.8, 1.1, 1.5, 2.0, 2.6, 3.2)
TARGETS = (1.0, 1.15, 1.25)
DIS = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)


def lcpu(t): return (t[:3] * torch.tensor([0.2126, 0.7152, 0.0722]).view(3, 1, 1)).sum(0, keepdim=True)


def gray(t): return (255 * lcpu(t)[0]).round().clamp(0, 255).byte().numpy()


def warp(img, flow):
    h, w = flow.shape[:2]
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    mx, my = gx + flow[..., 0], gy + flow[..., 1]
    a = img.permute(1, 2, 0).numpy()
    out = cv2.remap(a, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return torch.from_numpy(out).permute(2, 0, 1).clamp(0, 1), (mx, my)


def fuse(cur, prevs, stats):
    gc = gray(cur); acc, wsum = cur.clone(), torch.ones_like(cur[:1])
    lc = lcpu(cur)
    for p in prevs:
        gp = gray(p)
        if MODE == "global":  # one translation per frame (phase correlation): what a cheap shader pass could estimate
            (sx, sy), _ = cv2.phaseCorrelate(gc.astype(np.float32), gp.astype(np.float32))
            f_cp = np.empty(gc.shape + (2,), np.float32); f_cp[..., 0], f_cp[..., 1] = sx, sy; f_pc = -f_cp
        else:
            f_cp = DIS.calc(gc, gp, None); f_pc = DIS.calc(gp, gc, None)
        wp, (mx, my) = warp(p, f_cp)
        back = cv2.remap(f_pc, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        fb = np.sqrt(((f_cp + back) ** 2).sum(-1))
        ok = torch.from_numpy((fb < FB).astype(np.float32))[None]
        d = (lcpu(wp) - lc).abs()
        w = ok * torch.exp(-(d / TAU) ** 2)
        acc += w * wp; wsum += w
        stats.append(float(w.mean()))
    return acc / wsum


def gmid(x, y):
    lx, ly = luma(x[:, :3])[:, 0], luma(y[:, :3])[:, 0]
    return (spec_power(ly, .1, .3) / spec_power(lx, .1, .3)).sqrt()


def band(y):  # 0.1-0.5 c/px band-pass of luma via DoG, for a detail-error read-out
    l = luma(y[:, :3]); return ng.gblur(l, 0.6) - ng.gblur(l, 2.0)


def tiles():
    for scene in qd.SCENES:
        ref = qd._frames(scene, "Enhanced"); sel = qd.picks(scene)
        for u in qd.UPSCALERS:
            inp = qd._frames(scene, u); xs, fs, rs, ws = [], [], [], []
            for k in sel:
                seg, stem = k; prev = [(seg, f"{int(stem) - i:0{len(stem)}d}") for i in range(1, N + 1)]
                if not all(p in inp for p in prev): continue
                d, r = _img(inp[k]), _img(ref[k])
                st = []
                if MODE == "bilat":
                    fz = torch.from_numpy(cv2.bilateralFilter(d.permute(1, 2, 0).numpy(), 5, TAU, 1.0)).permute(2, 0, 1).clamp(0, 1); st.append(0.0)
                else: fz = fuse(d, [_img(inp[p]) for p in prev], st)
                for x, y in TILES:
                    sl = (slice(None), slice(y - M, y + T + M), slice(x - M, x + T + M))
                    td, tf, tr = d[sl], fz[sl], r[sl]
                    dy, dx = phase_shift(td, tr)
                    tr = fourier_shift(tr, -dy, -dx).clamp(0, 1)
                    lp = 255 * float((_blur(td[None]) - _blur(tr[None]))[..., M:-M, M:-M].square().mean().sqrt())
                    if abs(dy) <= 1 and abs(dx) <= 1 and lp <= 6:
                        c = (slice(None), slice(M, -M), slice(M, -M))
                        xs.append(td[c]); fs.append(tf[c]); rs.append(tr[c]); ws.append(np.mean(st))
            if xs: yield f"{scene}_{u}", torch.stack(xs), torch.stack(fs), torch.stack(rs), float(np.mean(ws))


@torch.inference_mode()
def main(out):
    im = ImageMetrics("cuda", dists=False); res = {}
    for fam, x, fz, ref, wmean in tiles():
        x, fz, ref = x.cuda(), fz.cuda(), ref.cuda()
        row = {"tiles": x.shape[0], "mean_prev_weight": wmean}
        for name, src in (("single", x), ("fused", fz)):
            g = [float(gmid(x, q8(ng.p15(S)(src)[:, :3].clamp(0, 1)) if S else src).mean()) for S in GRID]
            for t in TARGETS:
                if t < min(g) or t > max(g): row[f"{name} {t}"] = None; continue
                S = float(np.interp(t, g, GRID)); y = q8(ng.p15(S)(src)[:, :3].clamp(0, 1)) if S > 1e-6 else q8(src)
                lp = float(torch.as_tensor(im.score(y, ref[:, :3])["lpips"]).float().mean())
                det = float(255 * (band(y) - band(ref)).square().mean().sqrt())
                row[f"{name} {t}"] = {"S": S, "lpips": lp, "detail_rmse": det}
        for t in TARGETS:
            a, b = row.get(f"single {t}"), row.get(f"fused {t}")
            if a and b: row[f"rel {t}"] = {"lpips_pct": 100 * (b["lpips"] / a["lpips"] - 1), "d_detail": b["detail_rmse"] - a["detail_rmse"]}
        res[fam] = row
        print(fam, x.shape[0], f"w {wmean:.2f}", " | ".join(f"{t}: {row[f'rel {t}']['lpips_pct']:+.2f}% det {row[f'rel {t}']['d_detail']:+.3f}"
                                                         for t in TARGETS if f"rel {t}" in row), flush=True)
    for t in TARGETS:
        v = [r[f"rel {t}"]["lpips_pct"] for r in res.values() if f"rel {t}" in r]
        print(f"mean g_mid {t}: {np.mean(v):+.2f}% over {len(v)} families")
    json.dump({"N": N, "TAU": TAU, "FB": FB, "MODE": MODE, "families": res}, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
