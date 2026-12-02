---
name: "reshadefx-optimization"
description: "Use when writing, reviewing or optimizing ReShade FX (.fx/.fxh) shaders, e.g. SweetFX: measuring cost with ReShade Testing Initiative tools and RGA, and the lessons that make shaders cheaper."
---

> **Acuity project copy.** Upstream: CeeJayDK/agent-skills `skills/reshadefx-optimization/SKILL.md` at
> `a18663f38983354e330783e3f16f9078264d8155` (MIT, see LICENSE in this folder). The upstream text below is unchanged.
>
> **Acuity overrides (these win over anything below):**
> - **Git:** never stage, commit, branch, tag, push, create patches from new commits or publish. Section 5 "Deliver"
>   does not apply; leave changes in the working tree and report them (CLAUDE.md, AGENTS.md).
> - **Tools on this machine (Windows, MSVC build, no MinGW):** `bench/build_rti.bat` builds RTI into `bench/ext/rti-bin`
>   (`fxstat.exe`, `reshadefx_cli_fixed.exe`, `reshadefx_rga.exe`, `reshadefx_coverage.exe`; ReShade v6.8.0). RGA 2.15 is
>   `bench/ext/rga/rga.exe` (vk-spv-offline lists gfx11xx/gfx12xx only). SweetOpt 0.11.0 is `bench/ext/sopt-bin/bin/sopt-fx.exe`
>   (set `SOPT_FXSTAT`, `SOPT_RGA`). Setup and versions: `bench/research/TOOLS.md`. Baseline sweep: `python bench/_rti_baseline.py`.
> - **Static counts never replace real timing.** Every accepted change is also timed with the D3D11 harness
>   (`bench/_time_breakdown.py`, `bench/_time_perfmode.py`, normal and Performance Mode) on the RTX 5070 (NVIDIA), and
>   checked against the mirror (`candidate_ref.py`) and the full pipeline in `bench/research/ENGINEERING.md`.
> - **Ranges:** never hand SweetOpt narrower value ranges than SDR, scRGB, PQ and HLG and every slider allow. SweetOpt is
>   GPL: use its suggestions as ideas; write any accepted rewrite by hand in Acuity.fx (MIT), never paste generated code.

# ReShade FX shader optimization

Work measured, not guessed. Every change is compiled, measured on real GPU ISA,
checked for equivalence, and kept only if it is cheaper. Do not ask the user
whether a change helps: measure it.

The tools come from the [ReShade Testing Initiative](https://github.com/CeeJayDK/ReShade-Testing-Initiative)
(RTI): cross-platform command-line tools for compiling, testing and verifying
ReShade effects and reporting their cost.

## 1. Set up the tools (cloud sandbox or Linux)

```bash
git clone --depth 1 https://github.com/CeeJayDK/ReShade-Testing-Initiative.git rti
git clone --depth 1 https://github.com/CeeJayDK/SweetFX.git
git clone --depth 1 -b slim https://github.com/crosire/reshade-shaders.git rs   # ReShade.fxh
sudo apt-get install -y spirv-tools libspirv-tools-dev flex bison cmake
(cd rti && ./build_reshade_testing_initiative.sh)          # -> rti/bin/
# AMD Radeon GPU Analyzer (not bundled, ~280 MB). Check tags with git ls-remote;
# the tarball name is rga-linux-<major.minor>.tgz (2.14.2 has none, 2.14 does):
curl -sSL -o rga.tgz https://github.com/GPUOpen-Tools/radeon_gpu_analyzer/releases/download/2.14/rga-linux-2.14.tgz
tar xzf rga.tgz && rm rga.tgz   # -> rga-2.14.0.14/rga
```

Tools in `rti/bin`:
- `fxstat`: the main one. `--rga <path>` adds real RDNA3 ISA (VALU, TRANS,
  SALU, VMEM, SCRATCH, VGPRs, COST). `--json`, `--baseline old.json
  --fail-on-regression`, `--preset x.ini --effect-name X.fx`,
  `--no-performance-mode`, `--dxbc --shader-model 40|50`, `--dump dir`.
  (`--rga` exists from the fxstat-rga branch on. If missing, `--dump` the
  SPIR-V and run `rga -s vk-spv-offline -c gfx1100 --frag x.spv --isa o.isa -a o.csv`.)
- `reshadefx_cli_fixed`: compile check per backend. `--hlsl --shader-model 30`,
  `--glsl`, `--spirv`, `--list-entry-points`. Entry names differ per backend
  (`F__` HLSL SM4+, `E__` SPIR-V/SM3, `E_x` GLSL). List them, don't guess.
- `reshadefx_cli` is upstream's unmodified tool: it rejects `tex2Doffset` and
  sets `__RENDERER__` wrongly. Use the fixed one.

Known noise: DXBC SM3 via vkd3d fails for every effect (vkd3d bug), so for
D3D9 only check that `reshadefx_cli_fixed --hlsl --shader-model 30` accepts it.
FXC is unavailable off Windows.

## 2. Measure the right thing

- **Judge on GPU ISA (`--rga`), not pre-driver counts.** SPIR-V/DXBC counts
  are per *instruction*, so a float4 op counts the same as a scalar one, and
  struct/function scaffolding inflates them. Real case: CRT went +27 SPIR-V ALU
  while ISA cost went -76; a Monochrome fix that removed scratch memory showed
  as a +2 regression in SPIR-V.
- COST = VALU + 3 x TRANS (transcendentals are quarter rate). Compare VMEM
  (texture fetches) and SCRATCH separately. VGPRs decide occupancy.
- **Measure both modes.** Performance mode (uniforms baked to constants) is the
  shipped case; normal mode (live uniforms) is ReShade's default and the one
  many users actually run. Also measure non-default presets for settings that
  change code paths (e.g. font, pattern).
- Normal-mode static counts over-state shaders that branch on uniforms: those
  become cheap scalar branches (check the branch count). Only one path runs.
- Save a `--json --rga` baseline before editing, then diff with `--baseline`.

## 3. Verify equivalence

Instruction counts prove nothing about correctness. For each algebraic
rewrite, emulate old vs new in numpy float32 over dense input sweeps, including
edges (0, 1, 1-ulp, ties). Accept differences well below one 8-bit step
(1/255 = 3.9e-3) and say where they occur. Compile every changed file for
SPIR-V, GLSL, DXBC SM4 and SM5, and HLSL SM3.

## 4. Lessons that made shaders cheaper (measured on SweetFX)

**Memory and data layout**
- A local array built from uniforms and indexed by a non-constant is built in
  **scratch memory per pixel** (VRAM traffic, high VGPRs). Monochrome: 58->15
  VALU, 30->6 VGPRs by using a `static const` table plus a separate select for
  the one uniform (custom) entry.
- General principle (the author's): keep a small *current* set of values that
  is filled from a larger `static const` set, rather than one big mutable set.
  It reduces memory and register pressure.
- Loops over arrays need a constant bound or they can't unroll and the array
  goes to scratch. Loop to the max and guard (`if (i < count && ...)`).
  Nostalgia normal mode: 610->207 VALU.
- Small arrays (~4) become selects; from about a dozen entries the driver uses
  memory. A `static const` table with a per-pixel index becomes one cached
  `global_load` of a tiny driver-embedded table, usually far cheaper than a
  compare tree (ASCII: -34 VALU for one load).

**Settings: uniforms vs defines**
- Uniforms are needed for the live UI; performance mode bakes them. Settings
  that are not normal user settings (debug views, debug gradients, test
  switches) belong in preprocessor defines so they cost nothing in any mode.
- Structure uniform-driven choices so the per-pixel code stays small: select
  from constant tables by uniform instead of rebuilding data per pixel.

**ALU**
- Work per *lane*: use float3 when only .rgb is used (CRT did all beam math in
  float4 and threw alpha away).
- Hoist anything that depends only on per-pixel inputs out of functions called
  several times (CRT scanlineWeights x6 recomputed pow/rsqrt/normaliser).
- Use trig identities to replace vector transcendentals with scalar ones (CRT
  Lanczos: 8 sines from one sin/cos pair).
- Collapse linear chains: matrix -> op -> inverse matrix may reduce to a dot
  product (DPX: RGB was exactly inverse(XYZ)). Check inverses numerically.
- Drop terms common to all candidates in a min search (Nostalgia palette:
  |c|^2 is shared, compare dot(c, -2p) + |p|^2).
- `-rcp(rsqrt(x) * k)` -> `sqrt(x) * (-1/k)` (CAS, as AMD's reference does).
- Look for dead code: a clamp followed by a test the clamp makes impossible.
- Don't bother with rewrites the driver already does (ternary vs max, sharing a
  reciprocal): measure, and revert if neutral or worse. A hand-shared rcp in DPX
  made normal mode *worse* (+6 TRANS).

**Texture fetches / gather**
- Gather helps only for single-channel data in a 2x2 footprint (luma in alpha,
  depth). For RGB it needs 3 gathers per 2x2, so bilinear taps at half-pixel
  offsets (LumaSharpen, ASCII) are already better. Taps further apart than 2x2
  (Cartoon diagonals, FakeHDR rings) can't share a gather.
- Gather paths must use `__RENDERER__ >= 0xb000`, never `== 0xb000 ||
  == 0xb100` (that silently excluded DX12/GL/Vulkan in FXAA and SMAA).

**Per-API code paths**
- Use `#if __RENDERER__ >= 0xa000` for integer ops and dynamic constant
  indexing (D3D10+, OpenGL 0x10000, Vulkan 0x20000). D3D9 ps_3_0 has neither,
  so keep the float path there. ASCII: integer bit extract replaces
  `frac(n * exp2(-x-1))`.
- Renderer IDs: DX9 0x9000, DX10 0xa000, 10.1 0xa100, DX11 0xb000, 11.1
  0xb100, DX12 0xc000, OpenGL 0x10000, Vulkan 0x20000.

## 5. Deliver

Commit on a branch with before/after ISA numbers in the message, and deliver a
zip per repo that unpacks into the repo root (paths intact) plus a
`git format-patch`. Report per effect: perf and normal mode cost, VGPR and
scratch changes, what was tried and reverted, and any equivalence caveats.