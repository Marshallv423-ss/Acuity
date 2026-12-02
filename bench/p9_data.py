"""Phase 9 real-render splits (frozen 2026-12-01, before any phase-9 optimization).
dev  : CGVQD clips evaluated before phase 9 (xess_input_scale x12, nppd_spp x4, alsarr x4) -> diagnosis and fitting.
val  : xess_synthetic Park/Street (XeSS temporal-parameter distortions of seen scenes) -> selection.
test : unseen scenes, run once after freezing: xess_synthetic Bridge, spp Jungle1/2 (path-tracing sample counts),
       nvfruc Infiltrator/Meerkat (frame generation).
fresh: every CGVQD clip in none of the above (frozen 2026-12-01 after P11, before any evaluation on it): the
       remaining alsarr_shading_budget and nppd_spp levels, and num_gaussians (Gaussian-splatting renders)."""
import csv
from benchmark_rendered import CGVQD, material, extract, frames, clip_metadata

def _rows():
    return [r for r in csv.DictReader(open(CGVQD / "dmos.csv", encoding="utf-8-sig")) if r["distortion_level"] != "Ref"]

def clips(split):
    if split == "dev":
        sel = material()
    else:
        rows = _rows()
        if split == "val":
            sel = [r for r in rows if r["distortion_type"] == "xess_synthetic" and r["scene_name"] in ("Park", "Street")]
        elif split == "fresh":
            used = {r["dist_vid_path"] for r in material()}
            sel = [r for r in rows if r["dist_vid_path"] not in used and r["distortion_type"] not in ("xess_synthetic", "spp", "nvfruc")]
        elif split in ("splat_dev", "splat_test"):  # W15 (2026-12-01): fresh num_gaussians split by scene; Dock held out
            used = {r["dist_vid_path"] for r in material()}
            scene = "Clothes" if split == "splat_dev" else "Dock"
            sel = [r for r in rows if r["dist_vid_path"] not in used and r["distortion_type"] == "num_gaussians" and r["scene_name"] == scene]
        elif split == "test":
            sel = [r for r in rows if (r["distortion_type"] == "xess_synthetic" and r["scene_name"] == "Bridge")
                   or r["distortion_type"] in ("spp", "nvfruc")]
        else:
            raise ValueError(split)
        names = sorted({r[k] for r in sel for k in ("dist_vid_path", "ref_vid_path")})
        pending = [f"cgvqd/vids/{f}" for f in names if not (CGVQD / "vids" / f).is_file()]
        if pending:
            extract(pending)
    return [(f"{r['distortion_type']}/{r['scene_name']}/{r['distortion_label']}", CGVQD / "vids" / r["dist_vid_path"],
             CGVQD / "vids" / r["ref_vid_path"]) for r in sel]

def load(split, per_clip=4):
    """Yields (key, dist frames, ref frames) as (N,3,S,S) tensors, S = min(w, h) centre crop."""
    for key, dist, ref in clips(split):
        w, h, n, _ = clip_metadata(dist)
        picks = sorted({int(round(i * (n - 1) / (per_clip - 1))) for i in range(per_clip)})
        yield key, frames(dist, picks, min(w, h)), frames(ref, picks, min(w, h))
