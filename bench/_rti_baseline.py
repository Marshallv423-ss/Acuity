"""RTI/RGA static cost baseline of Acuity.fx across tiers, modes, paths and colour spaces.
fxstat (SPIR-V, optimised, RGA ISA for each --asic) and fxstat --dxbc (d3dcompiler_47, -O3 = ReShade runtime), each in
performance mode (uniforms baked) and normal mode. Tools: bench/build_rti.bat, bench/ext/rga (RGA 2.15).
usage: python _rti_baseline.py [out.json] [fx]   -> research/claude_rti_baseline_p11.json by default"""
import json, subprocess, sys, hashlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent
FXSTAT, RGA = ROOT / "ext/rti-bin/fxstat.exe", ROOT / "ext/rga/rga.exe"
FX = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT.parent / "Acuity.fx"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "research/claude_rti_baseline_p11.json"
ASICS = ("gfx1100", "gfx1201")  # RDNA3, RDNA4 (RGA 2.15 vk-spv-offline lists only gfx11xx/gfx12xx)

CONFIGS = {f"{t} A{a}": {"ACUITY_FAST": f, "ACUITY_ADAPTIVE": a} for t, f in (("HQ", 0), ("Fast", 1), ("Lite", 2)) for a in (0, 1, 2)}
CONFIGS.update({"HQ A1 compute": {"ACUITY_COMPUTE": 1}, "HQ A1 temporal": {"ACUITY_TEMPORAL": 1},
                "Lite A1 temporal": {"ACUITY_FAST": 2, "ACUITY_TEMPORAL": 1}})
for cs, n in (("scRGB", 2), ("PQ", 3), ("HLG", 4)):
    CONFIGS[f"HQ A1 {cs}"] = {"BUFFER_COLOR_SPACE": n}; CONFIGS[f"Lite A1 {cs}"] = {"ACUITY_FAST": 2, "BUFFER_COLOR_SPACE": n}


def run(defs, extra):
    cmd = [str(FXSTAT), "--json", *extra, *sum((["-D", f"{k}={v}"] for k, v in defs.items()), []), str(FX)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0: return {"error": (p.stderr or p.stdout)[-2000:]}
    d = json.loads(p.stdout)
    return {e["name"]: {k: e[k] for k in ("tex", "alu", "total", "alu_lanes", "trans_lanes") if k in e} | ({"isa": e["isa"]} if "isa" in e else {}) for e in d["entry_points"]}


if __name__ == "__main__":
    res = {"fx": str(FX.name), "sha256": hashlib.sha256(FX.read_bytes()).hexdigest(), "fxstat": "rti 11e4e05d, reshade v6.8.0, MSVC build",
           "rga": "2.15", "asics": ASICS, "configs": {}}
    for name, defs in CONFIGS.items():
        r = {}
        for mode, mflag in (("perf", []), ("normal", ["--no-performance-mode"])):
            for asic in ASICS:
                r[f"spirv {mode} {asic}"] = run(defs, mflag + ["--rga", str(RGA), "--asic", asic])
            r[f"dxbc {mode}"] = run(defs, mflag + ["--dxbc", "--dxbc-compiler", "d3dcompiler"])
        res["configs"][name] = r
        main = {k: v for k, v in r[f"spirv perf {ASICS[0]}"].items() if "PS" in k or "CS" in k} if "error" not in r[f"spirv perf {ASICS[0]}"] else r[f"spirv perf {ASICS[0]}"]
        print(name, {k: (v["isa"]["cost"], v["isa"]["vmem"], v["isa"]["vgprs"]) if isinstance(v, dict) and "isa" in v else v for k, v in main.items()}, flush=True)
    OUT.write_text(json.dumps(res, indent=1))
