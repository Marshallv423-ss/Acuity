"""QRISP (Qualcomm Rasterized Images for Super-resolution Processing; Mercier et al., ICCV 2023; Qualcomm research
licence, downloaded by the owner 2026-12-02, not redistributed). Unity scenes; only the three test scenes' 1080p folders
are used, extracted to bench/ext/qrisp/QRISP/TestSet/<Scene>/1080p/ (local, not tracked).

Protocol pre-registered in research/P17_RESEARCH.md ("Pre-registered fresh-data run: P17h vs P16 on QRISP"), with the
data details fixed before any frame was read:
- input: 1080p/DLSS2 (DLSS 2.2.11 in Unity) and 1080p/FSR (FSR 1.2) on the evaluation frames;
- reference: 1080p/Enhanced, the paper's target (2160p with MSAA x8, downsized 2x); 1080p/Native (no AA) is not used;
- 8-bit PNG used as stored (alpha dropped);
- frames pair by segment and file name; per scene, 8 frames spread evenly over the sorted (segment, frame) pairs present
  in input and reference whose frame index is >= 20; the same frames for both upscalers;
- tiles: srgd_data.TILES (three 512x512 tiles, 16 px margins), each reference aligned by phase correlation and accepted
  with the fh6_data rule (shift <= 1 px, low-pass RMSE <= 6 codes);
- families: one per scene and upscaler (6)."""
from pathlib import Path
import torch
from fh6_data import phase_shift, fourier_shift, _blur
from srgd_data import _img, TILES, M, T

ROOT = Path(__file__).parent / "ext" / "qrisp" / "QRISP" / "TestSet"
SCENES = ("AbandonedSchool", "SpaceShipDemo", "SeaPort")
UPSCALERS = ("DLSS2", "FSR")
PER_SCENE, FIRST = 8, 20


def _frames(scene, folder):
    d = ROOT / scene / "1080p" / folder
    return {(p.parent.name, p.stem): p for p in d.glob("*/*.png")}


def picks(scene):
    ref = _frames(scene, "Enhanced")
    common = set(ref)
    for u in UPSCALERS: common &= set(_frames(scene, u))
    names = sorted(k for k in common if int(k[1]) >= FIRST)
    assert names, f"no paired frames for {scene} under {ROOT}"
    return sorted({names[int(round(i * (len(names) - 1) / (PER_SCENE - 1)))] for i in range(PER_SCENE)})


def load(split="qrisp_test", info=None):
    for scene in SCENES:
        ref = _frames(scene, "Enhanced"); sel = picks(scene)
        for u in UPSCALERS:
            inp = _frames(scene, u); ds, rs = [], []
            for k in sel:
                d, r = _img(inp[k]), _img(ref[k])
                assert d.shape == r.shape == (3, 1080, 1920), (scene, u, k, tuple(d.shape), tuple(r.shape))
                for x, y in TILES:
                    td, tr = d[:, y - M:y + T + M, x - M:x + T + M], r[:, y - M:y + T + M, x - M:x + T + M]
                    dy, dx = phase_shift(td, tr)
                    tr = fourier_shift(tr, -dy, -dx).clamp(0, 1)
                    lp = 255 * float((_blur(td[None]) - _blur(tr[None]))[..., M:-M, M:-M].square().mean().sqrt())
                    ok = abs(dy) <= 1 and abs(dx) <= 1 and lp <= 6
                    if info is not None: info.append({"family": f"{scene}_{u}", "frame": "/".join(k), "tile": (x, y), "dy": dy, "dx": dx, "lowpass_rmse": lp, "accepted": ok})
                    if ok: ds.append(td[:, M:-M, M:-M]); rs.append(tr[:, M:-M, M:-M])
            if ds: yield f"qrisp/{scene}_{u}", torch.stack(ds), torch.stack(rs)


if __name__ == "__main__":  # acceptance report and domain gate only (no method), -> research/claude_qrisp_acceptance.json
    import json
    import candidate_ref as cr
    info, gate = [], {}
    for key, d, r in load(info=info):
        m = torch.cat([cr.regional(x[None].cuda(), 1)[0].flatten().cpu() for x in d])
        fam = key.split("/")[1]
        gate[fam] = {"tiles_accepted": int(d.shape[0]), "median_m": float(m.median()), "p10_m": float(m.quantile(.1)),
                     "p90_m": float(m.quantile(.9)), "pass": float(m.median()) <= 1.1}
        print(fam, gate[fam], flush=True)
    for i in info:
        if not i["accepted"]: print("rejected", i)
    fams = sorted({i["family"] for i in info})
    out = {"picks": {s: ["/".join(k) for k in picks(s)] for s in SCENES}, "tiles": info, "gate": gate,
           "families_total": len(fams), "families_passing_gate": sum(g["pass"] for g in gate.values())}
    out["run_allowed"] = out["families_passing_gate"] >= 4
    print("families passing gate:", out["families_passing_gate"], "/", len(fams), "run allowed:", out["run_allowed"])
    json.dump(out, open("research/claude_qrisp_acceptance.json", "w"), indent=1)
