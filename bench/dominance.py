"""Per-family dominance: for each competitor setting in Codex's frozen shortlist, find Acuity settings that are at least as
good in all five degradation families (sharp, blur, upscale, noise, alias LPIPS) and strictly better in one.
Selection on validation (mirror); confirmation on test (native GPU, run separately)."""
import json, sys
from pathlib import Path
from benchmark_spatial import family_means
from candidate_ref import Controls, spatial
from exp_spatial import score

FAMS = ("sharp", "blur", "upscale", "noise", "alias")
ROOT = Path(__file__).resolve().parent


def fams(rows):
    return {k: float(v.mean()) for k, v in family_means(rows, "lpips").items()}


def dominates(a, b):
    return all(a[f] <= b[f] for f in FAMS) and any(a[f] < b[f] for f in FAMS)


def acuity_grid(strengths=(0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2, 1.5, 1.85, 2.2)):
    out = {}
    for tier, name in ((0, "Acuity HQ"), (1, "Acuity Fast"), (2, "Acuity Lite")):
        for st in strengths:
            r = score(lambda x, s=st, t=tier: spatial(x, Controls(strength=s), t))
            out[f"{name} {st}"] = {f: r[f"lp_{f}"] for f in FAMS}
            print(f"{name} {st}", {f: round(r[f'lp_{f}'], 4) for f in FAMS}, flush=True)
    return out


if __name__ == "__main__":
    cache = ROOT / "research" / "claude_dominance_val_grid.json"
    grid = json.loads(cache.read_text()) if cache.exists() else acuity_grid()
    cache.write_text(json.dumps(grid, indent=1))
    comp = json.loads((ROOT / "research" / "validation_selected.json").read_text())["results"]
    report = {}
    for name, rows in comp.items():
        if name.startswith(("Input", "Acuity")):
            continue
        c = fams(rows)
        winners = [k for k, a in grid.items() if dominates(a, c)]
        report[name] = {"competitor": c, "dominated_by": winners}
        print(f"{name:32s} dominated by {len(winners):2d} Acuity settings" + (f", e.g. {winners[:3]}" if winners else "  <-- NOT DOMINATED"))
    (ROOT / "research" / "claude_dominance_val.json").write_text(json.dumps(report, indent=1))
