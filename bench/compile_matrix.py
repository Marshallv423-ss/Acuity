"""Compile Acuity.fx with ReShade's compiler for every renderer target, tier, temporal/compute switch and colour space.
D3D9 output is additionally compiled with the Windows SDK compiler the way ReShade's D3D9 runtime does it."""
import itertools, json, re, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FXC = ROOT / "build" / "reshadefxc.exe"
SDK = Path(r"C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\fxc.exe")
SHADER = ROOT.parent / "Acuity.fx"
TARGETS = {  # name: (__RENDERER__, backend args)
    "D3D9": ("0x9300", ["--hlsl", "--shader-model", "30"]),
    "D3D10": ("0xa000", ["--dxbc", "--shader-model", "40"]),
    "D3D11": ("0xb000", ["--dxbc", "--shader-model", "50"]),
    "D3D12": ("0xc000", ["--dxbc", "--shader-model", "51"]),
    "OpenGL": ("0x14600", ["--spirv"]),
    "Vulkan": ("0x20000", ["--spirv", "--vulkan-semantics"]),
}


def entries(target, fast, temporal, compute, adaptive=1):
    can_compute = target in ("D3D11", "D3D12", "OpenGL", "Vulkan")
    cs = can_compute and fast != 2 and (compute or temporal)
    stats = ["F__AcuityStatsVS", "F__AcuityBlockPS", "F__AcuityCellPS"] + ["F__AcuityScalePS"] if adaptive else []
    tangent = TANGENT if adaptive and fast == 0 and (not cs or CS_TANGENT()) and "AcuityGradientPS" in SHADER.read_text(encoding="utf-8") else []
    if LOCAL(): tangent = tangent[:1]  # D10 build (ACUITY_TANGENT_LOCAL=1): no tensor pass
    if tangent and can_compute and TANGENT_CS(): tangent = ["E__AcuityGradientCS_16_16_1"]  # P17h_cs: compute pre-pass (D3D11+)
    return ["F__AcuityVS"] + stats + tangent + (["E__AcuityCS_16_16_1", "F__AcuityApplyPS"] if cs else ["F__AcuityPS"])


TANGENT = ["F__AcuityGradientPS", "F__AcuityTensorPS"]  # P17c research shader's full-resolution pre-passes (HQ pixel path)
LOCAL = lambda: "AcuityTensorPS" not in SHADER.read_text(encoding="utf-8") or re.search(r"#define ACUITY_TANGENT_LOCAL [12]", SHADER.read_text(encoding="utf-8")) is not None  # no tensor pass (D10 builds, production P17)
CS_TANGENT = lambda: re.search(r"#define _ACUITY_TANGENT \(.*!_ACUITY_CS\)", SHADER.read_text(encoding="utf-8")) is None  # P18: pre-pass also on the compute path
TANGENT_CS = lambda: re.search(r"#define ACUITY_TANGENT_CS 1", SHADER.read_text(encoding="utf-8")) is not None


TIMEOUT = 300  # seconds per compiler call; a timed-out call is recorded as exit_code -1


def call(cmd):
    try:
        return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, -1, "", f"timeout after {TIMEOUT} s")


def combos():
    for target, fast, temporal, compute, space, adaptive in itertools.product(TARGETS, (0, 1, 2), (0, 1), (0, 1), (1, 2, 3, 4), (1, 0, 2)):
        if adaptive or space == 1:
            yield target, fast, temporal, compute, space, adaptive


def one(combo):
    """All compiles of one configuration, in its own temporary directory (safe to run in parallel)."""
    target, fast, temporal, compute, space, adaptive = combo
    rows = []
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        renderer, backend = TARGETS[target]
        defines = ["-D", f"__RENDERER__={renderer}", "-D", f"ACUITY_FAST={fast}", "-D", f"ACUITY_TEMPORAL={temporal}",
                   "-D", f"ACUITY_COMPUTE={compute}", "-D", f"BUFFER_COLOR_SPACE={space}", "-D", f"ACUITY_ADAPTIVE={adaptive}", "--width", "1920", "--height", "1080"]
        if target == "D3D9":
            out, err = d / "sm3.hlsl", d / "sm3.err"
            r = call([FXC, *backend, *defines, "-Fo", out, "-Fe", err, SHADER])
            diag = (err.read_text(errors="replace") if err.exists() else "") + r.stderr
            rows.append({"target": target, "entry": "(effect)", "fast": fast, "temporal": temporal, "compute": compute,
                         "space": space, "adaptive": adaptive, "exit_code": r.returncode, "diagnostics": diag.strip()})
            if r.returncode == 0:
                src = out.read_text(encoding="utf-8")
                ps = d / "sm3_ps.hlsl"
                ps.write_text("#define POSITION VPOS\n" + src, encoding="utf-8")
                sm3 = [("ps_3_0", "E__AcuityPS", ps), ("vs_3_0", "E__AcuityVS", out)]
                if adaptive:
                    sm3 += [("ps_3_0", "E__AcuityBlockPS", ps), ("ps_3_0", "E__AcuityCellPS", ps), ("vs_3_0", "E__AcuityStatsVS", out)]
                    sm3 += [("ps_3_0", "E__AcuityScalePS", ps)]
                    if fast == 0 and "AcuityGradientPS" in SHADER.read_text(encoding="utf-8"):
                        sm3 += [("ps_3_0", "E__AcuityGradientPS", ps)] + ([] if LOCAL() else [("ps_3_0", "E__AcuityTensorPS", ps)])
                for profile, entry, path in sm3:
                    (d / "a.asm").unlink(missing_ok=True)
                    q = call([SDK, "/nologo", "/T", profile, "/E", entry, "/O3", "/Fc", d / "a.asm", path])
                    slots = re.findall(r"approximately (\d+) instruction slots", (d / "a.asm").read_text(errors="replace")) if q.returncode == 0 else []
                    rows.append({"target": target, "entry": f"{entry} {profile}", "fast": fast, "temporal": temporal, "compute": compute,
                                 "space": space, "exit_code": q.returncode, "slots": int(slots[0]) if slots else None,
                                 "diagnostics": (q.stderr or "").strip()})
            return rows
        for entry in entries(target, fast, temporal, compute, adaptive):
            out, err = d / "o.bin", d / "o.err"
            out.unlink(missing_ok=True)
            r = call([FXC, *backend, "-E", entry, *defines, "-Fo", out, "-Fe", err, SHADER])
            diag = (err.read_text(errors="replace") if err.exists() else "") + r.stderr
            rows.append({"target": target, "entry": entry, "fast": fast, "temporal": temporal, "compute": compute, "space": space,
                         "exit_code": r.returncode, "size": out.stat().st_size if out.exists() else 0, "diagnostics": diag.strip()})
            err.unlink(missing_ok=True)
    return rows


def run(jobs=None):
    """Every configuration, in parallel (independent compiler processes); rows keep the serial order."""
    import os, time
    from concurrent.futures import ThreadPoolExecutor
    todo = list(combos()); jobs = jobs or min(8, os.cpu_count() or 4); t0 = time.time(); rows = []
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        for i, r in enumerate(ex.map(one, todo), 1):
            rows += r
            if i % 25 == 0 or i == len(todo):
                print(f"  [{i}/{len(todo)} configurations, {len(rows)} compiles, {time.time() - t0:.0f} s]", flush=True)
    return rows


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:  # optional: python compile_matrix.py variant.fx out.json [jobs]
        SHADER = Path(sys.argv[1]).resolve()
    jobs = int(sys.argv[3]) if len(sys.argv) > 3 else None  # optional third argument: parallel jobs (1 = serial)
    rows = run(jobs)
    bad = [r for r in rows if r["exit_code"] != 0 or r["diagnostics"]]
    (Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "research" / "claude_compile.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    print(f"{len(rows)} compiles, {len(bad)} with errors or diagnostics")
    for r in bad[:10]:
        print(r)
    for space in (1, 2, 3, 4):
        sm3 = [r["slots"] for r in rows if r.get("slots") and "ps_3_0" in r["entry"] and r["space"] == space]
        print(f"D3D9 ps_3_0 slots, colour space {space}: max", max(sm3) if sm3 else None)
