"""Compile every Acuity entry point the way ReShade's D3D11/D3D12 runtimes do (ReShade HLSL -> D3DCompile via the
Windows SDK fxc) and report every compiler warning. reshadefxc alone discards D3DCompile warnings on success."""
import itertools, json, re, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FXC = ROOT / "build" / "reshadefxc.exe"
SDK = Path(r"C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\fxc.exe")
SHADER = ROOT.parent / "Acuity.fx"


def check(shader=SHADER):
    rows = []
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for (api, renderer, sm), fast, temporal, compute, space, adaptive in itertools.product(
                (("D3D11", "0xb000", "50"), ("D3D12", "0xc000", "51")), (0, 1, 2), (0, 1), (0, 1), (1, 2, 3, 4), (1, 0, 2)):
            if not adaptive and space != 1:
                continue
            cs_path = fast != 2 and (compute or temporal)
            stats = [("F__AcuityStatsVS", "vs"), ("F__AcuityBlockPS", "ps"), ("F__AcuityCellPS", "ps")] + ([("F__AcuityScalePS", "ps")] if (adaptive >= 2 or fast != 2) else []) if adaptive else []
            entries = [("F__AcuityVS", "vs")] + stats + ([("E__AcuityCS_16_16_1", "cs"), ("F__AcuityApplyPS", "ps")] if cs_path else [("F__AcuityPS", "ps")])
            for entry, stage in entries:
                # Per-entry HLSL, exactly what ReShade's runtime hands to D3DCompile for this entry point.
                hlsl = d / "a.hlsl"
                r = subprocess.run([FXC, "--hlsl", "--shader-model", sm, "-E", entry, "-D", f"__RENDERER__={renderer}",
                                    "-D", f"ACUITY_FAST={fast}", "-D", f"ACUITY_TEMPORAL={temporal}", "-D", f"ACUITY_COMPUTE={compute}",
                                    "-D", f"BUFFER_COLOR_SPACE={space}", "-D", f"ACUITY_ADAPTIVE={adaptive}", "--width", "2560", "--height", "1440", "-Fo", hlsl, shader],
                                   capture_output=True, text=True)
                if r.returncode:
                    rows.append({"api": api, "fast": fast, "temporal": temporal, "compute": compute, "space": space,
                                 "entry": entry, "exit_code": r.returncode, "warnings": [r.stderr.strip() or "reshadefxc failed"]})
                    continue
                q = subprocess.run([SDK, "/nologo", "/T", f"{stage}_{sm[0]}_{sm[1]}", "/E", entry, "/O3", "/Fo", d / "o.cso", hlsl],
                                   capture_output=True, text=True)
                text = (q.stdout + q.stderr).splitlines()
                warns = sorted({re.sub(r"^.*?\): ", "", line) for line in text if ("warning" in line.lower() or "error" in line.lower()) and "X3579" not in line})  # ReShade filters X3579
                rows.append({"api": api, "fast": fast, "temporal": temporal, "compute": compute, "space": space,
                             "adaptive": adaptive, "entry": entry, "exit_code": q.returncode, "warnings": warns})
    return rows


if __name__ == "__main__":
    rows = check()
    bad = [r for r in rows if r["warnings"] or r.get("exit_code")]
    (ROOT / "research" / "claude_warning_check.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    print(f"{len(rows)} D3DCompile entry compiles, {len(bad)} with warnings or errors")
    for w in sorted({w for r in bad for w in r["warnings"]})[:20]:
        print("  ", w)
