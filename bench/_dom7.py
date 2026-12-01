"""Per-family dominance search for P7 on val (mirror); same method as dominance.py. -> research/claude_dominance_val_p7.json"""
import json
from pathlib import Path
import dominance as d
R = d.ROOT / "research"
cache = R / "claude_dominance_val_grid_p7.json"
grid = json.loads(cache.read_text()) if cache.exists() else d.acuity_grid((0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2, 1.5, 1.85, 2.2))
cache.write_text(json.dumps(grid, indent=1))
comp = json.loads((R / "validation_selected.json").read_text())["results"]
report = {}
for name, rows in comp.items():
    if name.startswith(("Input", "Acuity")):
        continue
    c = d.fams(rows)
    winners = [k for k, a in grid.items() if d.dominates(a, c)]
    report[name] = {"competitor": c, "dominated_by": winners}
    print(f"{name:32s} dominated by {len(winners):2d}" + (f", e.g. {winners[:3]}" if winners else "  <-- NOT DOMINATED"))
(R / "claude_dominance_val_p7.json").write_text(json.dumps(report, indent=1))
