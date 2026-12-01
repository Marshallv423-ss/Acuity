"""Interleaved D3D11 timestamps: new Acuity modes vs Codex's frozen candidate, the original and the native competitors."""
import json, random, statistics, tempfile
from pathlib import Path

from acuity_gpu import ROOT, SHADER, args_for, program
from candidate_gpu import image_file
from candidate_ref import Controls
from native_baselines import RUNNER, Setting, run_checked, runner_env, time as native_time
from time_restoration import photograph_tile

FROZEN = ROOT / "reference" / "AcuityCandidate.fx"


def acuity_entries():
    c = Controls()
    return {  # label: (shader, fast, compute, temporal)
        "Acuity HQ": (SHADER, 0, False, False), "Acuity Fast": (SHADER, 1, False, False),
        "Acuity Lite": (SHADER, 2, False, False), "Acuity HQ temporal": (SHADER, 0, False, True),
        "Acuity Fast temporal": (SHADER, 1, False, True),
        "Acuity HQ fixed": (SHADER, 0, False, False, 0), "Acuity Fast fixed": (SHADER, 1, False, False, 0),
        "Acuity Lite fixed": (SHADER, 2, False, False, 0), "Acuity HQ temporal fixed": (SHADER, 0, False, True, 0),
        "Acuity HQ regional": (SHADER, 0, False, False, 2), "Acuity Lite regional": (SHADER, 2, False, False, 2),
        "Codex HQ (frozen)": (FROZEN, 0, False, False), "Codex Fast (frozen)": (FROZEN, 1, False, False),
        "Codex HQ temporal (frozen)": (FROZEN, 0, False, True),
    }


def main(repeat=5, iters=120, out=ROOT / "research" / "claude_timing.json"):
    roles = json.loads((ROOT / "research" / "validation_shortlist_roles.json").read_text(encoding="utf-8"))
    natives = []
    for row in roles["native"].values():
        for key in ("default", "global"):
            r = row[key]
            natives.append(Setting(r["method"], tuple(r["values"]), r.get("default", False)))
    natives = list(dict.fromkeys(natives))
    doc = {}
    for w, h in ((3840, 2160), (1920, 1080)):
        progs = {}
        for label, (sh, fast, comp, tm, *rest) in acuity_entries().items():
            if sh == FROZEN:
                from native_baselines import compile_fx
                if tm:
                    ps, = compile_fx(sh, w, h, (("AcuityApplyPS", 4),), (f"ACUITY_FAST={fast}", "BUFFER_COLOR_SPACE=1", "ACUITY_TEMPORAL=1"))
                    cs = ps.with_name(ps.stem + "_cs8.hlsl")
                    cs.write_text(ps.read_text(encoding="utf-8").split("\nfloat4 main(float4", 1)[0] +
                                  "\n[numthreads(8, 8, 1)]\nvoid main(uint3 id : SV_DispatchThreadID, uint3 group : SV_GroupID, uint index : SV_GroupIndex)\n{\n    F__AcuityCS(id, group, index);\n}\n", encoding="utf-8")
                    progs[label] = (ps, {"GPURUN_ACUITY_CS": str(cs), "GPURUN_CS_GROUP": "8"}, tm)
                else:
                    ps, = compile_fx(sh, w, h, (("AcuityPS", 4),), (f"ACUITY_FAST={fast}", "BUFFER_COLOR_SPACE=1", "ACUITY_TEMPORAL=0"))
                    progs[label] = (ps, {}, tm)
            else:
                ps, opts = program(w, h, fast, comp, tm, 1, sh, *rest)
                progs[label] = (ps, opts, tm)
        times = {k: [] for k in [*progs, *(s.name for s in natives), "Original Acuity 1.0"]}
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "tile.f32"
            image_file(photograph_tile(w, h), src)
            jobs = [("acuity", k) for k in progs] + [("native", s) for s in natives] + [("native", Setting("Original Acuity", (1.0,)))]
            rng = random.Random(11)
            for _ in range(repeat):
                rng.shuffle(jobs)
                for kind, item in jobs:
                    if kind == "acuity":
                        ps, opts, tm = progs[item]
                        env = runner_env({**opts, "GPURUN_TIMING_INPUT": str(src)})
                        times[item].append(float(run_checked([RUNNER, ps, "--time", w, h, iters, *args_for(Controls(), tm)], env=env)))
                    else:
                        label = item.name if item.method != "Original Acuity" else "Original Acuity 1.0"
                        times[label].append(native_time(item, w, h, iters, src))
        doc[f"{w}x{h}"] = {k: statistics.median(v) for k, v in times.items() if v}
        for k, v in sorted(doc[f"{w}x{h}"].items(), key=lambda kv: kv[1]):
            print(f"{w}x{h} {v:.4f} ms  {k}", flush=True)
    out.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
