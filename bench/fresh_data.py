"""P22 fresh held-out data (built 2026-12-10, before any method was evaluated on it). Selection rules are fixed here and
in research/P22_RESEARCH.md ("Fresh held-out set"); only the acceptance report (no sharpener) may be run before a
frozen candidate's single held-out run.

Splits:
- qrisp_fresh: QRISP training scenes (qrisp_train_data.SPLITS, same scene exclusions and duplicate rule), segments that
  are neither among qrisp_train_data's spatial picks (N_SEG spread per scene) nor among _th_eval's still / moving
  temporal segments; per scene up to FRESH_SEG segments spread evenly over the remaining list. Input = arm_data's TAAU
  (qrisp_train_data.taau_segment, unchanged), reference = 1080p/Enhanced; tiles and acceptance as qrisp_train_data.
- gameir_fresh: GameIR train shard (gameir_data, Lanczos-3 x2 in linear light), sequences none of whose frames is among
  gameir_train's N_FRAMES picks; one frame per sequence (the middle of the sorted frames), at most GAMEIR_MAX sequences
  spread evenly; tiles and acceptance as gameir_data (no minimum tile count).
- fh6_test is fh6_data's frozen test split (unchanged; used once per frozen version, never in the P20-P22 cycles)."""
import json
from pathlib import Path
import torch
import qrisp_train_data as qt
import gameir_data as gd

FRESH_SEG, GAMEIR_MAX = 4, 32


def qrisp_segments():
    import _th_eval as th
    used_t = set(th.segments("moving")) | set(th.STILL)
    out = []
    for split, (scenes, calf) in qt.SPLITS.items():
        cal = json.load(open(Path(__file__).parent / "research" / calf))
        dup = qt.duplicates(split) if split != "qrisp_train" else {}
        for scene in scenes:
            if split != "qrisp_train":
                j = cal[scene]["jitter"]
                if not (0.35 <= abs(j["kx_phase"]) <= 0.75 and 0.35 <= abs(j["ky_phase"]) <= 0.75): continue
            segs = [g for g in qt.segments(scene) if g not in dup.get(scene, {})]
            spatial = {segs[int(round(i * (len(segs) - 1) / max(qt.N_SEG - 1, 1)))] for i in range(qt.N_SEG)}
            free = [g for g in segs if g not in spatial and (scene, g) not in used_t]
            if not free: continue
            n = min(FRESH_SEG, len(free))
            picks = sorted({free[int(round(i * (len(free) - 1) / max(n - 1, 1)))] for i in range(n)})
            out += [(scene, calf, g) for g in picks]
    return out


def gameir_frames():
    tf, pairs = gd._members("gameir_train"); keys = list(pairs)
    picked = {keys[int(round(i * (len(keys) - 1) / (gd.N_FRAMES - 1)))] for i in range(gd.N_FRAMES)}
    seqs = {}
    for k in keys: seqs.setdefault((k[0], k[1]), []).append(k)
    free = [sorted(v) for s, v in sorted(seqs.items()) if not any(k in picked for k in v)]
    n = min(GAMEIR_MAX, len(free))
    sel = sorted({int(round(i * (len(free) - 1) / max(n - 1, 1))) for i in range(n)})
    return tf, pairs, [free[i][len(free[i]) // 2] for i in sel]


def _tiles(d, r, tiles, M, T, info, meta):
    from fh6_data import phase_shift, fourier_shift, _blur
    ds, rs = [], []
    for x, y in tiles:
        td, tr = d[:, y - M:y + T + M, x - M:x + T + M], r[:, y - M:y + T + M, x - M:x + T + M]
        dy, dx = phase_shift(td, tr)
        tr = fourier_shift(tr, -dy, -dx).clamp(0, 1)
        lp = 255 * float((_blur(td[None]) - _blur(tr[None]))[..., M:-M, M:-M].square().mean().sqrt())
        ok = abs(dy) <= 1 and abs(dx) <= 1 and lp <= 6
        if info is not None: info.append({**meta, "tile": (x, y), "dy": dy, "dx": dx, "lowpass_rmse": lp, "accepted": ok})
        if ok: ds.append(td[:, M:-M, M:-M]); rs.append(tr[:, M:-M, M:-M])
    return ds, rs


def load(split, info=None):
    if split == "qrisp_fresh":
        from srgd_data import TILES, M, T
        by = {}
        cals = {}
        for scene, calf, seg in qrisp_segments():
            cal = cals.setdefault(calf, json.load(open(Path(__file__).parent / "research" / calf)))
            d, r = qt.taau_segment(scene, seg, cal[scene])
            ds, rs = _tiles(d, r, TILES, M, T, info, {"scene": scene, "segment": seg})
            by.setdefault(scene, ([], [])); by[scene][0].extend(ds); by[scene][1].extend(rs)
        for scene, (ds, rs) in sorted(by.items()):
            if ds: yield f"qrisp_fresh/{scene}", torch.stack(ds), torch.stack(rs)
    elif split == "gameir_fresh":
        tf, pairs, frames = gameir_frames(); by = {}
        for k in frames:
            lo, hi = gd._read(tf, pairs[k]["720p"]), gd._read(tf, pairs[k]["1440p"])
            d = gd.upscale(lo); r = torch.from_numpy(hi.astype("float32") / 255).permute(2, 0, 1)
            ds, rs = _tiles(d, r, gd.TILES, gd.M, gd.T, info, {"scene": k[0], "seq": k[1], "frame": k[2]})
            by.setdefault(k[0], ([], [])); by[k[0]][0].extend(ds); by[k[0]][1].extend(rs)
        for scene, (ds, rs) in sorted(by.items()):
            if ds: yield f"gameir_fresh/{scene}", torch.stack(ds), torch.stack(rs)
    else:
        raise ValueError(split)


if __name__ == "__main__":  # acceptance report only (no method is evaluated): python fresh_data.py split out.json
    import sys
    info = []; n = 0
    for key, d, r in load(sys.argv[1], info): n += d.shape[0]; print(key, d.shape[0], flush=True)
    acc = sum(i["accepted"] for i in info)
    print(f"{sys.argv[1]}: {acc} / {len(info)} tiles accepted")
    Path(sys.argv[2]).write_text(json.dumps({"split": sys.argv[1], "accepted": acc, "tiles": info}, indent=0, default=str))
