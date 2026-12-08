# External analysis tools (shader cost, compilation, optimization)

All third-party tools live in the ignored `bench/ext/` and are rebuilt or re-downloaded from the pinned sources below.
Nothing from them ships in `Acuity.fx`. Use them for every shader optimization (see the project skill
[.claude/skills/reshadefx-optimization/SKILL.md](../../.claude/skills/reshadefx-optimization/SKILL.md)); static counts
supplement, never replace, real D3D11 timing on the RTX 5070.

| Tool | Source (pinned) | Licence | Location | Setup |
|---|---|---|---|---|
| ReShade Testing Initiative (RTI): `fxstat`, `reshadefx_cli_fixed`, `reshadefx_rga`, `reshadefx_coverage` | github.com/CeeJayDK/ReShade-Testing-Initiative `11e4e05d80120f77335c339721a7f2618c3d36c0`, ReShade **v6.8.0** (its `RESHADE_VERSION`, RTI patches applied) | BSD-3 | `bench/ext/ReShade-Testing-Initiative`, binaries `bench/ext/rti-bin` | `bench/build_rti.bat` (MSVC 2022 + VS-bundled CMake/Ninja; this machine has no MinGW, which RTI's own script expects) |
| SPIRV-Tools + SPIRV-Headers (for fxstat/reshadefx_rga) | github.com/KhronosGroup, `main` at build time (revisions printed by `build_rti.bat`; fxstat reports v2026.5) | Apache-2.0 | `bench/ext/SPIRV-Tools` | `bench/build_rti.bat` |
| AMD Radeon GPU Analyzer | GPUOpen-Tools/radeon_gpu_analyzer release **2.15**, `rga-windows-x64-2.15.zip`, SHA-256 `1dd6fc63baa3ea00f0c4daf208b6139ca924566dd4305a77da0b6c5e52df2377` (matched the release digest) | AMD EULA (see its folder) | `bench/ext/rga` | unzip |
| SweetOpt | github.com/CeeJayDK/sopt release **v0.11.0**, `SweetOpt-0.11.0-windows-x64.zip`, SHA-256 `6806b913a76f6cd75e073454c5b452ec80ae1bbd16ff7e52e26177dcab018808` (matched `SHA256SUMS.txt`); source checkout `8cbd2a0f` for docs | GPL (tool only; never copy its output into Acuity.fx) | `bench/ext/sopt-bin`, source `bench/ext/sopt` | unzip |
| ReShadeFX optimization skill | github.com/CeeJayDK/agent-skills `a18663f38983354e330783e3f16f9078264d8155` | MIT | project copy `.claude/skills/reshadefx-optimization/` (with Acuity overrides) | — |

## What each measures

- **fxstat** (`--rga bench/ext/rga/rga.exe --asic gfx1100|gfx1201`): SPIR-V counts after SPIRV-Tools optimisation and AMD
  ISA from RGA's offline Vulkan compiler: VALU, TRANS (quarter rate), SALU, VMEM, scratch, VGPRs, COST = VALU + 3·TRANS.
  `--dxbc --dxbc-compiler d3dcompiler` counts the DXBC that ReShade hands D3D10–12 drivers (d3dcompiler_47, -O3).
  Performance mode (uniforms baked to their defaults) is fxstat's default; `--no-performance-mode` keeps live uniforms.
  RGA 2.15's `vk-spv-offline` mode lists only RDNA3 (gfx11xx) and RDNA4 (gfx12xx). No NVIDIA ISA tool is installed
  (SweetOpt's `--sass` needs the CUDA toolkit's ptxas/nvdisasm), so NVIDIA cost comes only from real timing.
- **reshadefx_cli_fixed**: ReShade v6.8.0's compiler with RTI's fixes; per-backend compile checks (`--hlsl --shader-model
  30|40|50`, `--glsl`, `--spirv`, `--dxbc`, `--list-entry-points`, `--spec-constants` = performance mode).
- **sopt-fx** (`--cost-model nvidia-blackwell --isa`, env `SOPT_FXSTAT`, `SOPT_RGA`): searches cheaper equivalent forms
  of arithmetic statements and writes switchable variants plus a report to `bench/ext/sopt-out/<config>`.
- **Real timing**: `bench/time_claude.py` family on D3D11 (`gpurun.exe`, GPU timestamps). `ACUITY_PERF_MODE=1` makes
  `native_baselines.compile_fx` pass `--spec-constants` to the ReShade compiler, i.e. ReShade Performance Mode with
  default UI values baked (affects the .fx effects: Acuity, LumaSharpen, ReShade CAS, AdaptiveSharpen, original Acuity;
  AMD CAS/RCAS and NIS run AMD's/NVIDIA's reference HLSL with constant buffers in both modes).

## Commands

```
bench\build_rti.bat
python bench\_rti_baseline.py                       # -> research/claude_rti_baseline_p11.json
python bench\_rti_baseline.py out.json shader.fx --jobs 4 --timeout 600 [--seed old.json ...]
#   cached by generated SPIR-V (bench/ext/rti-cache/rga.json), incremental and resumable; see the docstring
#   parallel RGA measured (4 identical runs, machine not idle): 297 s with 1 job, 192 s with 2, 157 s with 4.
#   Other CPU or GPU jobs slow it a lot: the 44-run P17d + cap sweep took 2277 s alongside other work.
python bench\_time_breakdown.py research\claude_timing_breakdown_p11.json
set ACUITY_PERF_MODE=1 & python bench\_time_perfmode.py research\claude_timing_perfmode_p11.json
```
