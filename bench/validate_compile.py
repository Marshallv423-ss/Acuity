"""Exercise ReShade FX code generation and D3DCompile for all shipping variants."""
import argparse
from itertools import product
from pathlib import Path
import subprocess
import tempfile

from benchmark_spatial import write_json
from candidate_gpu import CANDIDATE
from native_baselines import FXC


def build_matrix():
    results = []
    backends = (("D3D10", "--dxbc", 40, "0xa000"),
                ("D3D11/12", "--dxbc", 50, "0xb000"),
                ("OpenGL 4.6", "--glsl", 50, "0x14600"),
                ("Vulkan", "--spirv", 50, "0x21100"))
    with tempfile.TemporaryDirectory() as work:
        output = Path(work) / "shader.out"
        for (label, mode, sm, renderer), fast, temporal, color in product(backends, (0, 1), (0, 1), (1, 2, 3, 4)):
            supports_compute = temporal and sm == 50
            if mode == "--glsl":
                entries = (None,)
            elif mode == "--spirv":
                entries = ("E__AcuityVS", "E__AcuityApplyPS", "E__AcuityCS_8_8_1") if supports_compute else (
                    "E__AcuityVS", "E__AcuityPS")
            else:
                entries = ("F__AcuityVS", "F__AcuityApplyPS", "E__AcuityCS_8_8_1") if supports_compute else (
                    "F__AcuityVS", "F__AcuityPS")
            for entry in entries:
                args = [str(FXC), mode, "--shader-model", str(sm), "--width", "147", "--height", "103",
                        "-D", "__RENDERER__=" + renderer, "-D", f"ACUITY_FAST={fast}",
                        "-D", f"ACUITY_TEMPORAL={temporal}", "-D", f"BUFFER_COLOR_SPACE={color}"]
                if mode == "--spirv":
                    args.append("--vulkan-semantics")
                if entry:
                    args.extend(("-E", entry))
                output.unlink(missing_ok=True)
                task = subprocess.run([*args, "-Fo", str(output), str(CANDIDATE)], text=True, capture_output=True)
                result = {"target": label, "entry": entry, "fast": fast, "temporal_requested": temporal,
                          "space": color, "exit_code": task.returncode,
                          "size": output.stat().st_size if output.is_file() else 0,
                          "diagnostics": (task.stdout + task.stderr).strip()}
                if task.returncode != 0 or not result["size"]:
                    raise RuntimeError(result)
                results.append(result)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    matrix = build_matrix()
    write_json(args.output, matrix)
    for label in dict.fromkeys(result["target"] for result in matrix):
        rows = [result for result in matrix if result["target"] == label]
        print(f"{label:14s} {len(rows)} artifacts, {sum(bool(row['diagnostics']) for row in rows)} with diagnostics")
