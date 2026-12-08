"""Compile every Acuity entry point the way ReShade's D3D11/D3D12 runtimes do (ReShade HLSL -> D3DCompile via the
Windows SDK fxc) and report every compiler warning. reshadefxc alone discards D3DCompile warnings on success."""
import itertools, json, re, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FXC = ROOT / "build" / "reshadefxc.exe"
SDK = Path(r"C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\fxc.exe")
SHADER = ROOT.parent / "Acuity.fx"


TIMEOUT = 300  # seconds per compiler call; a timed-out call is reported as a failure


def call(cmd):
    try:
        return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, -1, "", f"timeout after {TIMEOUT} s")


def one(args):
    """All entries of one configuration, in its own temporary directory (safe to run in parallel)."""
    shader, (api, renderer, sm), fast, temporal, compute, space, adaptive = args
    rows = []
    cs_path = fast != 2 and (compute or temporal)
    stats = [("F__AcuityStatsVS", "vs"), ("F__AcuityBlockPS", "ps"), ("F__AcuityCellPS", "ps")] + [("F__AcuityScalePS", "ps")] if adaptive else []
    cs_tangent = re.search(r"#define _ACUITY_TANGENT \(.*!_ACUITY_CS\)", Path(shader).read_text(encoding="utf-8")) is None  # P18: pre-pass also on the compute path
    if adaptive and fast == 0 and (not cs_path or cs_tangent) and "AcuityGradientPS" in Path(shader).read_text(encoding="utf-8"):
        stats = stats + [("F__AcuityGradientPS", "ps")] + ([] if "AcuityTensorPS" not in Path(shader).read_text(encoding="utf-8") or __import__("re").search(r"#define ACUITY_TANGENT_LOCAL [12]", Path(shader).read_text(encoding="utf-8")) else [("F__AcuityTensorPS", "ps")])  # P17c research pre-passes (D10: no tensor pass)
        if re.search(r"#define ACUITY_TANGENT_CS 1", Path(shader).read_text(encoding="utf-8")):  # P17h_cs: compute pre-pass
            stats = [s for s in stats if s[0] != "F__AcuityGradientPS"] + [("E__AcuityGradientCS_16_16_1", "cs")]
    entries = [("F__AcuityVS", "vs")] + stats + ([("E__AcuityCS_16_16_1", "cs"), ("F__AcuityApplyPS", "ps")] if cs_path else [("F__AcuityPS", "ps")])
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for entry, stage in entries:
            # Per-entry HLSL, exactly what ReShade's runtime hands to D3DCompile for this entry point.
            hlsl = d / "a.hlsl"
            r = call([FXC, "--hlsl", "--shader-model", sm, "-E", entry, "-D", f"__RENDERER__={renderer}",
                      "-D", f"ACUITY_FAST={fast}", "-D", f"ACUITY_TEMPORAL={temporal}", "-D", f"ACUITY_COMPUTE={compute}",
                      "-D", f"BUFFER_COLOR_SPACE={space}", "-D", f"ACUITY_ADAPTIVE={adaptive}", "--width", "2560", "--height", "1440", "-Fo", hlsl, shader])
            if r.returncode:
                rows.append({"api": api, "fast": fast, "temporal": temporal, "compute": compute, "space": space,
                             "entry": entry, "exit_code": r.returncode, "warnings": [r.stderr.strip() or "reshadefxc failed"]})
                continue
            q = call([SDK, "/nologo", "/T", f"{stage}_{sm[0]}_{sm[1]}", "/E", entry, "/O3", "/Fo", d / "o.cso", hlsl])
            text = (q.stdout + q.stderr).splitlines()
            warns = sorted({re.sub(r"^.*?\): ", "", line) for line in text if ("warning" in line.lower() or "error" in line.lower() or "timeout" in line.lower()) and "X3579" not in line})  # ReShade filters X3579
            rows.append({"api": api, "fast": fast, "temporal": temporal, "compute": compute, "space": space,
                         "adaptive": adaptive, "entry": entry, "exit_code": q.returncode, "warnings": warns})
    return rows


def check(shader=SHADER, jobs=None):
    """Every configuration in parallel (independent compiler processes); rows keep the serial order."""
    import os, time
    from concurrent.futures import ThreadPoolExecutor
    todo = [(shader, *c) for c in itertools.product((("D3D11", "0xb000", "50"), ("D3D12", "0xc000", "51")), (0, 1, 2), (0, 1), (0, 1), (1, 2, 3, 4), (1, 0, 2))
            if c[5] or c[4] == 1]
    jobs = jobs or min(8, os.cpu_count() or 4); t0 = time.time(); rows = []
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        for i, r in enumerate(ex.map(one, todo), 1):
            rows += r
            if i % 20 == 0 or i == len(todo):
                print(f"  [{i}/{len(todo)} configurations, {len(rows)} entries, {time.time() - t0:.0f} s]", flush=True)
    return rows


if __name__ == "__main__":
    import sys  # optional: python warning_check.py variant.fx out.json [jobs]
    jobs = int(sys.argv[3]) if len(sys.argv) > 3 else None  # optional third argument: parallel jobs (1 = serial)
    rows = check(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else SHADER, jobs)
    bad = [r for r in rows if r["warnings"] or r.get("exit_code")]
    (Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "research" / "claude_warning_check.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    print(f"{len(rows)} D3DCompile entry compiles, {len(bad)} with warnings or errors")
    for w in sorted({w for r in bad for w in r["warnings"]})[:20]:
        print("  ", w)
