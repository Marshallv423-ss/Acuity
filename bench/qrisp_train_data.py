"""QRISP training scenes as fresh temporal-upscaler data (cycle PS validation, pre-registered in research/P17_RESEARCH.md).
Qualcomm QRISP (research licence accepted by the owner; archives downloaded by the owner). DLSS/FSR output exists only for
the test scenes, so the temporal-upscaler output is produced here with arm_data's TAAU (fixed before this cycle):
jitter-aware Gaussian reconstruction of the 3x3 low-res samples, bicubic reprojection of the previous output along the
motion vectors, clamp to the 3x3 low-res min/max, lerp(history, current, ALPHA0 + ALPHA1 * q). Working space is linear
light (sRGB decode of the 8-bit PNGs); output is sRGB-encoded and quantized to 8 bits.

Inputs per scene (extracted to bench/ext/qrisp/QRISP/<Scene>/): 540p/MipBiasMinus1Jittered (colour), 540p/
MotionVectorsMipBiasMinus1 (scene motion without jitter), 540p/MipBiasMinus1 (unjittered colour, only to measure the
jitter convention), 540p/CameraData (jitter offsets); reference 1080p/Enhanced (2160p MSAA x8, downsized 2x).
Conventions not stated by the dataset are measured from the inputs alone (no reference, no sharpener): motion-vector
sign/scale by warping the previous unjittered frame onto the current one; jitter sign/scale by phase correlation of the
jittered vs unjittered render of the same frame. They are printed and stored by `python qrisp_train_data.py calib`.

Evaluation (fixed before any sharpener runs on these scenes): per scene, 12 segments spread evenly over the sorted
segments; in each, TAAU runs over frames 0..29 and frame 29 is scored (29 frames of history; rule "frames >= 20").
Tiles: srgd_data.TILES (three 512x512, 16 px margins) under the fh6_data acceptance rule. Families = scene."""
import json, os, sys
from pathlib import Path
os.environ.setdefault("OPENCV_IO_ENABLE_OPENEXR", "1")
import numpy as np, torch, cv2
import torch.nn.functional as F
from PIL import Image
from arm_data import SIGMA, ALPHA0, ALPHA1

ROOT = Path(__file__).parent / "ext" / "qrisp" / "QRISP"
SPLITS = {  # split -> (scenes, calibration file); folder names are matched case-insensitively at extraction
    "qrisp_train": (("SciFifacility", "FloodedGrounds", "CBApocalypse"), "claude_p17fr_qrisp_train_calib.json"),
    # fresh validation of CB j (pre-registered in research/P17_RESEARCH.md before these archives were downloaded)
    "qrisp_train2": (("FloodedGroundsBridges", "ScifiBase", "ScifiBaseNightStartStop", "ScifiBaseStartStop",
                      "SunTemple", "SunTempleBush", "SunTempleLamps"), "claude_p17cbv_qrisp_train2_calib.json")}
SCENES, _CAL = SPLITS["qrisp_train"]
CALIB = Path(__file__).parent / "research" / _CAL
GROUPS = {"FloodedGroundsBridges": "FloodedGrounds", "ScifiBase": "ScifiBase", "ScifiBaseNightStartStop": "ScifiBase",
          "ScifiBaseStartStop": "ScifiBase", "SunTemple": "SunTemple", "SunTempleBush": "SunTemple", "SunTempleLamps": "SunTemple"}
N_SEG, LAST = 12, 29


def _scene_dir(scene):
    for d in ROOT.iterdir():
        if d.name.lower().replace("-", "") == scene.lower().replace("-", ""): return d
    raise FileNotFoundError(scene)


def _srgb_dec(x): return torch.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def _srgb_enc(r): return torch.where(r <= 0.0031308, 12.92 * r, 1.055 * r.clamp_min(0.0031308) ** (1 / 2.4) - 0.055)


def _png(p): return torch.from_numpy(np.asarray(Image.open(p).convert("RGB"), np.float32) / 255).permute(2, 0, 1)


def _exr(p):
    """Minimal OpenEXR scanline reader (HALF channels, NO or ZIP/ZIPS compression), written here because the installed
    cv2 has no OpenEXR support. Follows the public OpenEXR file layout: header attributes, chunk offset table, then per chunk
    y, size and zlib data with the byte predictor and the even/odd byte interleave. Returns {channel: (h, w) float32}."""
    import struct, zlib
    b = open(p, "rb").read(); assert b[:4] == b"v/1\x01", p
    i, h = 8, {}
    while b[i] != 0:
        n = b[i:b.index(0, i)].decode(); i += len(n) + 1
        t = b[i:b.index(0, i)].decode(); i += len(t) + 1
        sz = struct.unpack_from("<i", b, i)[0]; i += 4; h[n] = b[i:i + sz]; i += sz
    i += 1
    x0, y0, x1, y1 = struct.unpack("<4i", h["dataWindow"]); w, hh = x1 - x0 + 1, y1 - y0 + 1
    chs, c = [], h["channels"]; j = 0
    while c[j] != 0:
        n = c[j:c.index(0, j)].decode(); j += len(n) + 1; pt = struct.unpack_from("<i", c, j)[0]; j += 16
        assert pt == 1, (p, n, "only HALF supported"); chs.append(n)
    comp = h["compression"][0]; assert comp in (0, 2, 3), (p, comp)
    lines = {0: 1, 2: 1, 3: 16}[comp]; nchunk = (hh + lines - 1) // lines
    offs = struct.unpack_from(f"<{nchunk}Q", b, i)
    out = {n: np.empty((hh, w), np.float16) for n in chs}
    for o in offs:
        y, size = struct.unpack_from("<ii", b, o); data = b[o + 8:o + 8 + size]
        nl = min(lines, y1 - y + 1); raw = nl * len(chs) * w * 2
        if size < raw:
            t = np.frombuffer(zlib.decompress(data), np.uint8).astype(np.int32)
            t = ((np.cumsum(t - 128) + 128) & 0xFF).astype(np.uint8)  # predictor: t[k] = t[k-1] + d[k] - 128 (mod 256), t[0] = d[0]
            hlf = (len(t) + 1) // 2; u = np.empty_like(t); u[0::2] = t[:hlf]; u[1::2] = t[hlf:]
            data = u.tobytes()
        a = np.frombuffer(data, "<f2").reshape(nl, len(chs), w)
        for k, n in enumerate(chs): out[n][y - y0:y - y0 + nl] = a[:, k]
    return {n: v.astype(np.float32) for n, v in out.items()}


def _mv(p):
    a = _exr(p)
    return torch.from_numpy(a["R"]), torch.from_numpy(a["G"])  # raw (R, G); which one is vertical is measured in calibrate()


def _jit(p):
    j = json.load(open(p))["jitter_offset"]; return float(j["x"]), float(j["y"])


def segments(scene):
    d = _scene_dir(scene) / "540p" / "MipBiasMinus1Jittered"
    return sorted(s.name for s in d.iterdir() if s.is_dir())


def _paths(scene, seg, t):
    d = _scene_dir(scene); f = f"{t:04d}"
    return {"c": d / "540p" / "MipBiasMinus1Jittered" / seg / f"{f}.png", "u": d / "540p" / "MipBiasMinus1" / seg / f"{f}.png",
            "mv": d / "540p" / "MotionVectorsMipBiasMinus1" / seg / f"{f}.exr", "cam": d / "540p" / "CameraData" / seg / f"{f}.json",
            "ref": d / "1080p" / "Enhanced" / seg / f"{f}.png"}


def calibrate(scene, n=6):
    """Motion-vector convention (channel assignment, sy, sx, scale) and jitter convention (sign, scale) from the inputs alone."""
    from fh6_data import phase_shift
    segs = segments(scene); picks = [segs[int(round(i * (len(segs) - 1) / (n - 1)))] for i in range(n)]
    best = {}
    for swap in (0, 1):
     for sy in (1, -1):
        for sx in (1, -1):
            for k in (0.5, 1.0, 2.0):
                err = []
                for seg in picks:
                    p0, p1 = _paths(scene, seg, 10), _paths(scene, seg, 11)
                    a, b = _png(p0["u"]).mean(0), _png(p1["u"]).mean(0); h, w = b.shape
                    vy, vx = _mv(p1["mv"])[::-1] if swap else _mv(p1["mv"])
                    yy, xx = torch.meshgrid(torch.arange(h, dtype=torch.float32), torch.arange(w, dtype=torch.float32), indexing="ij")
                    gx = (xx + 0.5 - sx * k * vx * w) / w * 2 - 1; gy = (yy + 0.5 - sy * k * vy * h) / h * 2 - 1
                    warped = F.grid_sample(a[None, None], torch.stack((gx, gy), -1)[None], mode="bilinear", padding_mode="border", align_corners=False)[0, 0]
                    err.append(float((warped - b)[16:-16, 16:-16].abs().mean()))
                best[(swap, sy, sx, k)] = float(np.mean(err))
    ident = []  # no-warp baseline: previous unjittered frame vs current
    for seg in picks:
        a, b = _png(_paths(scene, seg, 10)["u"]).mean(0), _png(_paths(scene, seg, 11)["u"]).mean(0)
        ident.append(float((a - b)[16:-16, 16:-16].abs().mean()))
    mvc = min(best, key=best.get)
    js = []  # measured shift of the jittered render relative to the unjittered one vs the stored offset
    for seg in picks:
        for t in range(0, 16):
            p = _paths(scene, seg, t)
            dy, dx = phase_shift(_png(p["u"]), _png(p["c"])); jx, jy = _jit(p["cam"])
            js.append((dx, dy, jx, jy))
    js = np.array(js)
    kx = float(np.linalg.lstsq(js[:, 2:3], js[:, 0], rcond=None)[0][0]); ky = float(np.linalg.lstsq(js[:, 3:4], js[:, 1], rcond=None)[0][0])
    res = {"mv": {"swap": mvc[0], "sy": mvc[1], "sx": mvc[2], "scale": mvc[3], "warp_err": best[mvc], "no_warp_err": float(np.mean(ident)),
                  "all": {str(k): v for k, v in best.items()}},
           # used: measured sign, magnitude 0.5 (offsets are in output-resolution pixels; phase correlation 0.47-0.65 and a 0.1 px
           # grid search 0.25-0.64 together bracket 0.5 on all three scenes: research/P17_RESEARCH.md, cycle PS QRISP train)
           "jitter": {"kx": 0.5 * float(np.sign(kx)), "ky": 0.5 * float(np.sign(ky)), "kx_phase": kx, "ky_phase": ky, "fit_rmse_px": float(np.sqrt(np.mean((js[:, 0] - kx * js[:, 2]) ** 2 + (js[:, 1] - ky * js[:, 3]) ** 2))),
                      "n": len(js)}}
    return res


def taau_segment(scene, seg, cal, device="cuda"):
    """TAAU over frames 0..LAST of one segment; returns (display output of frame LAST (3,1080,1920), its reference)."""
    mvc, jc = cal["mv"], cal["jitter"]
    c0 = _png(_paths(scene, seg, 0)["c"]); h, w = c0.shape[-2:]; H, W = 2 * h, 2 * w
    yy, xx = torch.meshgrid(torch.arange(H, device=device, dtype=torch.float32), torch.arange(W, device=device, dtype=torch.float32), indexing="ij")
    px, py = xx + 0.5, yy + 0.5; li, lj = (yy // 2).long(), (xx // 2).long()
    hist = None
    for t in range(LAST + 1):
        p = _paths(scene, seg, t)
        c = _srgb_dec(_png(p["c"]).to(device))
        jx, jy = _jit(p["cam"])
        # sample position of low-res pixel (i, j): its centre displaced by the content shift measured in calibration
        ox, oy = -jc["kx"] * jx, -jc["ky"] * jy
        num = torch.zeros(3, H, W, device=device); den = torch.zeros(H, W, device=device); q = torch.zeros(H, W, device=device)
        lo = torch.full((3, H, W), 1e9, device=device); hi = torch.full((3, H, W), -1e9, device=device)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                i, j = (li + di).clamp(0, h - 1), (lj + dj).clamp(0, w - 1)
                sx, sy = (j.float() + 0.5 + ox) * 2, (i.float() + 0.5 + oy) * 2
                wgt = torch.exp(-((px - sx) ** 2 + (py - sy) ** 2) / (2 * SIGMA * SIGMA))
                v = c[:, i, j]
                num += wgt * v; den += wgt; q = torch.maximum(q, wgt)
                lo = torch.minimum(lo, v); hi = torch.maximum(hi, v)
        cur = num / den.clamp_min(1e-8)
        if hist is None: out = cur
        else:
            vy, vx = _mv(p["mv"])[::-1] if mvc["swap"] else _mv(p["mv"])
            vy = F.interpolate(vy[None, None].to(device), size=(H, W), mode="bilinear", align_corners=False)[0, 0]
            vx = F.interpolate(vx[None, None].to(device), size=(H, W), mode="bilinear", align_corners=False)[0, 0]
            my, mx = mvc["sy"] * mvc["scale"] * vy * H, mvc["sx"] * mvc["scale"] * vx * W  # hr pixels
            g = torch.stack(((px - mx) / W * 2 - 1, (py - my) / H * 2 - 1), -1)[None]
            rep = F.grid_sample(hist[None], g, mode="bicubic", padding_mode="border", align_corners=False)[0]
            rep = torch.minimum(torch.maximum(rep, lo), hi)
            out = rep + (ALPHA0 + ALPHA1 * q).clamp(0, 1) * (cur - rep)
        hist = out
    q8 = lambda x: (x * 255).round() / 255
    return q8(_srgb_enc(out.clamp(0, 1))).cpu(), _png(_paths(scene, seg, LAST)["ref"])


def _frame0(scene, seg): return _png(_paths(scene, seg, 0)["c"])


def duplicates(split="qrisp_train2", tol=0.5 / 255):
    """Segments of `split` whose frame-0 jittered colour matches (mean |diff| <= tol) a segment of an already scored scene
    or of an earlier archive in the split's list. Returns {scene: {seg: matched 'scene/seg'}}."""
    seen = [(s, g, _frame0(s, g)) for s in SPLITS["qrisp_train"][0] for g in segments(s)]
    dup = {}
    for scene in SPLITS[split][0]:
        mine = []
        for g in segments(scene):
            f = _frame0(scene, g)
            hit = next((f"{s}/{h}" for s, h, ref in seen if ref.shape == f.shape and float((ref - f).abs().mean()) <= tol), None)
            if hit: dup.setdefault(scene, {})[g] = hit
            mine.append((scene, g, f))
        seen += mine
    return dup


def load(split="qrisp_train", info=None):
    from fh6_data import phase_shift, fourier_shift, _blur
    from srgd_data import TILES, M, T
    scenes, calf = SPLITS[split]
    cal = json.load(open(Path(__file__).parent / "research" / calf))
    dup = duplicates(split) if split != "qrisp_train" else {}
    for scene in scenes:
        if split != "qrisp_train":
            j = cal[scene]["jitter"]
            if not (0.35 <= abs(j["kx_phase"]) <= 0.75 and 0.35 <= abs(j["ky_phase"]) <= 0.75):
                print("excluded (jitter estimate outside 0.35-0.75):", scene); continue
        segs = [g for g in segments(scene) if g not in dup.get(scene, {})]
        if not segs: continue
        picks = sorted({segs[int(round(i * (len(segs) - 1) / max(N_SEG - 1, 1)))] for i in range(N_SEG)})
        ds, rs = [], []
        for seg in picks:
            d, r = taau_segment(scene, seg, cal[scene])
            for x, y in TILES:
                td, tr = d[:, y - M:y + T + M, x - M:x + T + M], r[:, y - M:y + T + M, x - M:x + T + M]
                dy, dx = phase_shift(td, tr)
                tr = fourier_shift(tr, -dy, -dx).clamp(0, 1)
                lp = 255 * float((_blur(td[None]) - _blur(tr[None]))[..., M:-M, M:-M].square().mean().sqrt())
                ok = abs(dy) <= 1 and abs(dx) <= 1 and lp <= 6
                if info is not None: info.append({"scene": scene, "segment": seg, "tile": (x, y), "dy": dy, "dx": dx, "lowpass_rmse": lp, "accepted": ok})
                if ok: ds.append(td[:, M:-M, M:-M]); rs.append(tr[:, M:-M, M:-M])
        if ds: yield f"{split}/{scene}", torch.stack(ds), torch.stack(rs)


if __name__ == "__main__":  # python qrisp_train_data.py [calib|dups] [split]
    args = sys.argv[1:]; split = next((a for a in args if a in SPLITS), "qrisp_train")
    scenes, calf = SPLITS[split]; calp = Path(__file__).parent / "research" / calf
    if "calib" in args:
        out = {s: calibrate(s) for s in scenes}
        for s, v in out.items(): print(s, "swap", v["mv"]["swap"], v["mv"]["sy"], v["mv"]["sx"], v["mv"]["scale"], f"warp {v['mv']['warp_err']:.4f} vs none {v['mv']['no_warp_err']:.4f}", "jitter", {k: round(x, 3) for k, x in v["jitter"].items() if k != "n"})
        json.dump(out, open(calp, "w"), indent=1)
    elif "dups" in args:
        d = duplicates(split); print({s: len(v) for s, v in d.items()}, json.dumps(d)[:2000])
    else:  # acceptance report only (no method)
        info = []
        for key, d, r in load(split, info=info): print(key, tuple(d.shape))
        if split != "qrisp_train":
            json.dump(info, open(Path(__file__).parent / "research" / f"claude_p17cbv_{split}_accept.json", "w"), indent=0, default=lambda o: o.item() if hasattr(o, "item") else str(o))
        for s in scenes:
            v = [i for i in info if i["scene"] == s]; print(s, f"{sum(i['accepted'] for i in v)}/{len(v)}", f"lp median {np.median([i['lowpass_rmse'] for i in v]):.2f}" if v else "")
