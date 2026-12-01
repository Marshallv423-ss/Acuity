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
    stats = ["F__AcuityStatsVS", "F__AcuityBlockPS", "F__AcuityCellPS"] + (["F__AcuityScalePS"] if (adaptive >= 2 or fast != 2) else []) if adaptive else []
    return ["F__AcuityVS"] + stats + (["E__AcuityCS_16_16_1", "F__AcuityApplyPS"] if cs else ["F__AcuityPS"])


def run():
    rows = []
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for target, fast, temporal, compute, space, adaptive in itertools.product(TARGETS, (0, 1, 2), (0, 1), (0, 1), (1, 2, 3, 4), (1, 0, 2)):
            if not adaptive and space != 1:
                continue
            renderer, backend = TARGETS[target]
            defines = ["-D", f"__RENDERER__={renderer}", "-D", f"ACUITY_FAST={fast}", "-D", f"ACUITY_TEMPORAL={temporal}",
                       "-D", f"ACUITY_COMPUTE={compute}", "-D", f"BUFFER_COLOR_SPACE={space}", "-D", f"ACUITY_ADAPTIVE={adaptive}", "--width", "1920", "--height", "1080"]
            if target == "D3D9":
                out, err = d / "sm3.hlsl", d / "sm3.err"
                r = subprocess.run([FXC, *backend, *defines, "-Fo", out, "-Fe", err, SHADER], capture_output=True, text=True)
                diag = (err.read_text(errors="replace") if err.exists() else "") + r.stderr
                row = {"target": target, "entry": "(effect)", "fast": fast, "temporal": temporal, "compute": compute,
                       "space": space, "adaptive": adaptive, "exit_code": r.returncode, "diagnostics": diag.strip()}
                rows.append(row)
                if r.returncode == 0:
                    src = out.read_text(encoding="utf-8")
                    ps = d / "sm3_ps.hlsl"
                    ps.write_text("#define POSITION VPOS\n" + src, encoding="utf-8")
                    sm3 = [("ps_3_0", "E__AcuityPS", ps), ("vs_3_0", "E__AcuityVS", out)]
                    if adaptive:
                        sm3 += [("ps_3_0", "E__AcuityBlockPS", ps), ("ps_3_0", "E__AcuityCellPS", ps), ("vs_3_0", "E__AcuityStatsVS", out)]
                        sm3 += [("ps_3_0", "E__AcuityScalePS", ps)] if (adaptive >= 2 or fast != 2) else []
                    for profile, entry, path in sm3:
                        q = subprocess.run([SDK, "/nologo", "/T", profile, "/E", entry, "/O3", "/Fc", d / "a.asm", path], capture_output=True, text=True)
                        slots = re.findall(r"approximately (\d+) instruction slots", (d / "a.asm").read_text(errors="replace")) if q.returncode == 0 else []
                        rows.append({"target": target, "entry": f"{entry} {profile}", "fast": fast, "temporal": temporal, "compute": compute,
                                     "space": space, "exit_code": q.returncode, "slots": int(slots[0]) if slots else None,
                                     "diagnostics": (q.stderr or "").strip()})
                continue
            for entry in entries(target, fast, temporal, compute, adaptive):
                out, err = d / "o.bin", d / "o.err"
                r = subprocess.run([FXC, *backend, "-E", entry, *defines, "-Fo", out, "-Fe", err, SHADER], capture_output=True, text=True)
                diag = (err.read_text(errors="replace") if err.exists() else "") + r.stderr
                rows.append({"target": target, "entry": entry, "fast": fast, "temporal": temporal, "compute": compute, "space": space,
                             "exit_code": r.returncode, "size": out.stat().st_size if out.exists() else 0, "diagnostics": diag.strip()})
                err.unlink(missing_ok=True)
    return rows


if __name__ == "__main__":
    rows = run()
    bad = [r for r in rows if r["exit_code"] != 0 or r["diagnostics"]]
    (ROOT / "research" / "claude_compile.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    print(f"{len(rows)} compiles, {len(bad)} with errors or diagnostics")
    for r in bad[:10]:
        print(r)
    for space in (1, 2, 3, 4):
        sm3 = [r["slots"] for r in rows if r.get("slots") and "ps_3_0" in r["entry"] and r["space"] == space]
        print(f"D3D9 ps_3_0 slots, colour space {space}: max", max(sm3) if sm3 else None)
