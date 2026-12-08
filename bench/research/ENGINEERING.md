# Engineering notes: code map, change pipeline, pitfalls

The algorithm and its maths are described in [METHOD.md](METHOD.md); exact benchmark commands are in [REPRODUCE.md](REPRODUCE.md). This file covers how the code is organised and how to change it safely.

## Acuity.fx code map (about 1200 lines)

| Section | Contents |
|---|---|
| Compile-time switches | `ACUITY_FAST` (0 HQ, 1 Fast, 2 Lite), `ACUITY_TEMPORAL`, `ACUITY_COMPUTE` (forces the compute path; for testing only), `BUFFER_COLOR_SPACE` (1 SDR, 2 scRGB, 3 PQ, 4 HLG). Derived: `_ACUITY_CAN_COMPUTE` (D3D11+ / GL 4.3+ / Vulkan), `_ACUITY_LITE`, `_ACUITY_SPARSE`, `_ACUITY_HISTORY`, `_ACUITY_CS`. |
| Uniforms | `Preset`, `Strength`, `Stability` ("Fine-pattern protection"), `GrainThreshold`, `Overshoot` ("Extra contrast allowance"), `OvershootFloor`, `DebugView`. With history: `TemporalStability`, `AcuityFrame`, `AcuityFrameMS`. |
| Fitted constants | `_ACUITY_CROSS/DIAGONAL/OUTER` (kN, kD, kF), `_FREQ`, `_BASE`, `_RATIO`, `_TRANSITION`, `_MARGIN`, `_PEAK`, `_GRAIN`, set per HQ or Fast. Lite: `_ACUITY_LITE_GAIN` 3.75, `_LITE_FREQ` 1/0.22, `_LITE_MARGIN` 0.015. `_ACUITY_PEAK_GATE` 0.3. Values mirror `FITS` in `candidate_ref.py`. |
| `AcuitySettings()` / `AcuityMinimum()` / `AcuityVS` | Resolve the presets once per draw in the VS and pass `nointerpolation` `TEXCOORD1` (float4 strength, protection, grain, margin) and `TEXCOORD2` (minimum). Lite transforms its settings in the VS. |
| `AcuityFinite`, `AcuityLuma`, `AcuityCue` | Sanitizing per colour space; perceptual luma (Rec.709 code values, scRGB `sqrt(Y)/(1+sqrt(Y))`, BT.2020 code values for PQ/HLG); slope cue (green code value, or perceptual luma for scRGB). |
| `AcuityEvidence` (Fast), `AcuityOverlap` (HQ) | Per-triplet slope terms. |
| `AcuityResolve` | Shared core for HQ and Fast: bands, Nyquist protection, gain, grain support, gated peak allowance, p=4 smooth limiter. Returns `AcuityProbe` (delta, confidence, contrast, limits, cross). |
| `AcuityAnalyze` | Pixel-path fetches: 13 texels for Fast, 21 for HQ. Where the softness gate g < 1 (P9 band term): Y − 5×5 blur via `AcuityBand`, with the 16 off-axis texels as 4 bilinear quadrant fetches (`_ACUITY_QUAD`, sampler `AcuityBackBufferLinear`), or 12 point taps for scRGB. `AcuityCS` reads them from shared luma. |
| Edge-directed terms (`_ACUITY_TANGENT` = `ACUITY_TANGENT` (default 1) && ADAPTIVE ≥ 1 && HQ; P17 pixel path, since P18 also compute/temporal) | Pass **Gradient** (`AcuityGradientPS`, `AcuityStatsVS`, before Restore) writes `AcuityGradientTex` (RGBA16F, full resolution) from a 5×5 luma window: x = band term (`AcuityBand`), y = pixel-scale detail term, zw = coherence² × (cos 2a, sin 2a) of the binomial-3×3-windowed Sobel structure tensor, with +2 added to the length where the second derivative along the gradient of the binomial-blurred luma is negative (shock side). In `AcuityAnalyze`: `AcuityTangentFrame` decodes tangent and coherence (cos 2a from the full length, then the flag is removed); `AcuityTangentBand` averages the band term at ±3 px along the tangent (`AcuityGradientLinear`), caps it at 1.25 × \|own\| and blends by coherence²; the shock step adds 0.5·coh²·(clamp(3×3 max or min − c, ±1.25\|own\|) − own) (`AcuityShockConcave`); `AcuityTangentDetail` gives the ±2 px detail taps (coherence⁴), faded by softness m 1.2→1.6 (`AcuityRegionSoftness`) and ramped by Strength 1.2→2.0. `AcuityChroma` (`_ACUITY_CHROMA`, SDR) adds 0.5·S·band high-pass of C = RGB − luma, clamped to C's 3×3 range, weighted by clamp((m − 1)/0.4), after `AcuityApply` in `AcuityPS` (not in debug views). `ACUITY_TANGENT=0` compiles all of this out (P16 bit-exact). P18: the pixel path calls the shared helpers `AcuityTangentDetailTerm` (detail with fade and ramp) and `AcuityEdgeBand` (tangent band + shock step); `AcuityCS` calls the same helpers (3×3 max/min from the shared tile) before `AcuityResolve`, so the corrected value enters the history; its history match additionally tests luma on the 2 px cross (tile taps nn/ss/ww/ee against 4 history loads), because the terms read up to 4 px away. `AcuityApplyPS` adds the chroma term after `AcuityApply` (spatial, not in history; `AcuityBackBufferLinear` is declared on the compute path when `_ACUITY_CHROMA`). Research switches of the experimental builds (`ACUITY_TANGENT_LOCAL/CAP/DETAIL/EXACT/REUSE/CS`, `ACUITY_LIMIT_GROW`) exist only in `bench/experimental/AcuityP17*.fx`. |
| `AcuityLiteDelta(pix, c, settings, minimum, gate)` | Lite tier. Where gate.x < 1 (P11) it blends toward the band term, with the axis texels at distance 2 as point taps and the off-axis texels as `_ACUITY_QUAD` bilinear quadrants (16 point taps for scRGB). |
| `AcuitySetLuma`, `AcuityDecode/Encode`, `AcuityApply` | Gamut-preserving SDR luma shift; PQ/HLG linear-multiplier path; scRGB bounded shift. Lite in SDR uses an additive shift. |
| Compute block (`_ACUITY_CS`) | 16×16 groups and a 20×20 shared tile. `AcuityHistory0/1` (R32U, luma + delta packed as fp16) and `AcuityTileTags` (per-group frame and settings stamp). `AcuityCS` computes the delta and blends history; `AcuityApplyPS` applies it. |
| Regional statistics (`ACUITY_ADAPTIVE`, default 1) | **`_ACUITY_REGIONAL` = ADAPTIVE ≥ 1 (P11; up to P10 Lite in mode 1 had no softness statistics).** `_ACUITY_SCALE_STRENGTH` = ADAPTIVE ≥ 2. `AcuityRegional(settings, pix, out gate)` returns gate = (saturate(2m − 1), 8·nf²) ((1, 0) without the softness statistics). gate.x multiplies `peakAllowance` (P8) and blends the pixel-scale amount with the band term in `AcuityResolve` (P9; P10 band gain `_ACUITY_BAND_GAIN · settings.x · (1 − settings.y · nyquist)`); gate.y raises the band's grain threshold to 3·nf. `AcuityBackBufferLinear` is declared after the statistics textures, for adaptive PS builds outside scRGB, so the register order stays backbuffer, blocks, cells, scale, filtered backbuffer (t4). The two-pass Lite noise-floor variant was removed in P11 (it is in `bench/baselines/AcuityP10.fx`). **Three-pass statistics, described next:** **Block pass** writes `AcuityBlockTex` (RGBA32F, ⌈W/8⌉×⌈H/8⌉) from `AcuityBlockPS`: 4 sites per block via `AcuitySite`, two `tex2DgatherG` each, giving (overlap, TV, \|2×2 checker\| of both quads, site count). **Cell pass** writes `AcuityCellTex` (RG32F, ⌈blocks/8⌉) from `AcuityCellPS`: ratio (the pivot if ΣTV ≤ 1e-4) and noise floor (min over the cell's blocks of mean \|checker\|). **Scale pass** writes `AcuityScaleTex` (RG32F, cell size) from `AcuityScalePS`: the median-of-9 network over the 3×3 cell ratios gives m = clamp(1+4(med−0.45), 0.5, 2), plus the centre noise floor. `AcuityRegional(settings, pix)` makes one bilinear fetch (sampler s1) and returns settings with strength × m (mode 2 only) and grain threshold √(g²+nf²) (Lite: squared). It is used by `AcuityPS` and `AcuityCS`. All three passes use `AcuityStatsVS`. |
| Technique | With ADAPTIVE: passes Blocks, Cells and Scale first, then (P17, `_ACUITY_TANGENT`; P18 on every path) pass Gradient. Then `_ACUITY_CS`: pass Restore (CS) + pass Apply (VS+PS); otherwise a single pass Restore (`AcuityVS` + `AcuityPS`). |

## Python mirrors: use the right one

- **[candidate_ref.py](../candidate_ref.py) is the authoritative mirror of the shipping shader.**
  - `spatial(img, Controls(...), fast)` with `fast` = False (HQ), True (Fast) or 2 (Lite).
  - `sequence(...)` for temporal.
  - `analyze()` returns the intermediates.
  - Flags `USE_PEAK_GATE=False` and `HQ_GREEN_CUE=False` reproduce Codex's frozen candidate.
- [exp_spatial.py](../exp_spatial.py) holds torch variants of HQ for experiments. Its `score(fn)` gives the val composite, family LPIPS and edge-probe stats in about a minute.
- `shader_ref.py`, `acuity.py`, `optimize.py`, `ablate*.py`, `final_*.py` and the phase-1 Kodak/Urban100 scripts mirror the **original** Acuity. They are historical; do not use them for the current shader.
- [methods.py](../methods.py) has torch ports of competitors, which are only approximate. Benchmarks use **native** competitor shaders via [native_baselines.py](../native_baselines.py) (method names include `Acuity HQ/Fast/Lite`, `Codex HQ/Fast`).

## Mandatory pipeline after any change to Acuity.fx

Run everything from `bench/`.

1. Update `candidate_ref.py` so the mirror matches the shader exactly. P17's HQ edge-directed terms are mirrored by `p17_sets.set_cbj5` (generalised to every control in `_p17j_parity.py`), not by `candidate_ref.py`; `candidate_ref.py` mirrors everything else (= P16, and HQ with `ACUITY_TANGENT=0`).
2. `python candidate_gpu.py --output research/claude_gpu_validation.json` checks GPU parity (for P17 HQ also `python _p17j_parity.py ../Acuity.fx out.json`; float-order-sensitive shock-side and tangent pixels are documented in P17_RESEARCH.md "P17j"). It covers 168 spatial cases (3 tiers × 4 colour spaces, with NaN/Inf, borders, alpha, presets and debug views) and 5 temporal sequences. Every case must pass.
3. `python compile_matrix.py` runs the ReShade compiles (including the stats entries, `ACUITY_ADAPTIVE` 1 and 2 for every colour space, and 0 for colour space 1) (D3D9/10/11/12, GL, Vulkan × tiers × temporal/compute × colour spaces) and writes `research/claude_compile.json`.
4. `python warning_check.py` compiles each entry with ReShade's HLSL fed to the SDK `fxc`, as the D3D11/12 runtimes do. It must report **0 warnings** (X3579 is filtered, as ReShade does).
5. Timing: `python time_claude.py` runs the full interleaved session (writes `research/claude_timing.json`). `python perf_probe.py a.fx b.fx` gives quick A/B at 4K. Keep the GPU idle; differences under about 2% are noise.
6. Quality: `exp_spatial.score` on val for iteration. Held-out runs follow [REPRODUCE.md](REPRODUCE.md) (test split once, after freezing).
7. Record the new SHA-256 in [STATUS.md](STATUS.md).

## GPU harness (`bench/gpu/gpurun.cpp`, D3D11)

Rebuild with `cmd //c E:\sharpening\Acuity\bench\gpu\build.bat` from Git Bash, or `cmd /d /c gpu\build.bat` from `bench`.

Environment switches added for Acuity:

| Variable | Effect |
|---|---|
| `GPURUN_EFFECT_VS=F__AcuityVS` | **Required for Acuity.** It compiles the effect's own VS and binds the constant buffer to the VS stage. Without it, the settings arrive as zero; one invalid timing run was caused this way. |
| `GPURUN_CS_GROUP=16` | Compute group edge (default 8). |
| `GPURUN_FLOAT_INPUT` | Unclamped float input for HDR tests. |
| `GPURUN_TEX1` | Second input texture. |
| `GPURUN_STATS=file.hlsl` | Regional-statistics passes run before the main pass:<br>• `block_main` (RGBA32F, ⌈W/8⌉), bound at t1<br>• `cell_main` (RG32F, ⌈blocks/8⌉), bound at t2<br>• `scale_main` (RG32F, cell size), bound at t3 for PS and CS<br>Temporal history moves to t4/t5. `GPURUN_STATS_PASSES=2` (Lite in mode 1 up to P10; still used for `baselines/AcuityP10.fx`) skips `scale_main`, binds the cells at t2 for PS and CS, and moves history to t3/t4. This matches ReShade's register layout (backbuffer, blocks, cells, scale, history). In 3-pass PS runs without history, the backbuffer is also bound at t4 for P9's `AcuityBackBufferLinear` (gpurun rebuilt 2026-12-01). `candidate_gpu.compile_program` and `acuity_gpu.program` set it automatically. With stats, `GPURUN_FRAMES` + `GPURUN_CB_UPDATES` also work for spatial runs (independent frames in one launch). |
| `GPURUN_FULLRES=file.hlsl`, `GPURUN_FULLRES_SLOTS` | Optional full-resolution RGBA16F pre-passes, used by the P17c research shader. The entries `full0_main`, `full1_main`, … are drawn after the statistics passes. The slots spec lists, per pass (`:`-separated), the t-slots its output is bound to afterwards (e.g. `5:6,7`). `GPURUN_FULLRES_FLOAT32` switches the targets to RGBA32F. `acuity_gpu.fullres_options` sets these from the generated HLSL's registers; other shaders are unaffected. |

| P18 compute/temporal path (`gpu/gpurun_p18.exe`, built from the current `gpurun.cpp`; `gpurun.exe` is the older build) | The full-resolution pre-pass also runs before the compute pass (`GPURUN_FULLRES` with `GPURUN_ACUITY_CS`) and its output is bound for PS and CS. `GPURUN_HISTORY_SLOT` moves the history SRVs to the slot ReShade assigned (after the pre-pass textures); `GPURUN_LINEAR_INPUT_SLOT` binds the backbuffer for `AcuityBackBufferLinear` (chroma) in the apply pass. `acuity_gpu.cs_fullres_options` sets them from the generated HLSL; for shaders without a pre-pass it returns nothing (older builds behave as before). P18 scripts select it via `_p18_consistency.RUNNER`. |

Other variables are listed in `gpurun.cpp`.

ReShade compiler: `bench/build/reshadefxc.exe`, built from the pinned ReShade source. It takes `--hlsl --shader-model 50 -E <entry> -D NAME=VAL --width W --height H -Fo out.hlsl Acuity.fx`. Entry names are mangled: `F__AcuityPS`, `F__AcuityVS`, `F__AcuityApplyPS`, `E__AcuityCS_16_16_1`. ps_3_0 checks need `E__` wrappers and a `#define POSITION VPOS` preamble (see `compile_matrix.py`). `reshadefxc` alone hides D3DCompile warnings, which is why `warning_check.py` exists.

## Pitfalls already hit

- **Since P17/P18, `candidate_gpu.py` and `_equiv_gpu.py` need care (P19):** `candidate_gpu.py` mirrors P16-style HQ (`candidate_ref.py`), so run it on an `ACUITY_TANGENT=0` copy of the shader (unique file stem) and check the edge-directed terms with `_p17j_parity.py` and `_p19_soft_parity.py` (soft tiles, where the chroma term is active). `_equiv_gpu.py` uses `gpu/gpurun.exe`, which cannot run the P18 compute pre-pass; use `_p19_equiv.py` (same cases through `gpurun_p18.exe`; `EQUIV_BASE` sets the base shader). `candidate_ref.SCRGB_GAIN=False` reproduces P18-and-earlier scRGB in the mirror.

- **In-game captures (Dawnwalker):** F9 is the game's quick-load, so do not bind ReShade's screenshot key to it. Keys sent with SendInput do not trigger XButton2. `ReShade.ini` `SaveBeforeShot=1` gives exact before/after pairs. The overlay's Reload re-reads `ReShade.ini` and the preset file, which is how restored files take effect without restarting. `import _p9_pareto` sets `cr.BAND = None` (P8); scripts that import it must restore `SHIP_BAND`.

- **Never run regional-statistics Acuity through an image atlas.** `native_baselines.batch` packs images into one atlas. Acuity's 64 px cells and 3×3 median would then mix neighbouring tiles; the error was up to 0.079 vs the exact mirror. `batch` now routes adaptive Acuity to `stack()`, which runs each image alone via `GPURUN_FRAMES`. Native adaptive benchmark runs before 2026-11-30c (e.g. `claude_val_motion_adaptive.json`) were contaminated; mirror-based results (`eval_*.py`) were not.
- **Sampler declaration order sets the harness's texture registers.** ReShade emits one texture register per sampler in declaration order; a new sampler declared before the statistics textures shifted them and broke parity (mean error 0.04). ReShade itself binds by reflection, so only the harness cares. `BUFFER_PIXEL_SIZE` exists only in `ReShade.fxh`; Acuity uses `1 / float2(BUFFER_WIDTH, BUFFER_HEIGHT)`.
- **`p9_proto.py` executes a copy of `candidate_ref.analyze` with `BAND = None`.** Setting `cr.BAND` does not affect that copy. P8 baseline rows in phase-9 scripts set `cr.BAND = None`.
- **Acuity.fx has CRLF line endings.** Byte-level edits that match on `\n` silently miss lines. Use the Edit tool.
- **Write files only after composing them.** `open(p, "w")` truncates at once; an encode error before `write` leaves an empty file (STATUS.md was rebuilt this way once, from git and the transcript). Compose the text first, use `encoding="utf-8"` (the console default is cp1252), and keep LF endings for Markdown.
- **Hardware bilinear is not bit-exact** (about 0.2% of the filtered value on the RTX 5070). The adaptive spatial parity cases therefore allow `floor + 0.003 × max correction`, while fixed-strength cases keep 1e-5. Timing probes for pass variants: `_tprobe.py` (scratch variants under `_variants/`).

- **Python `open()` without `encoding='utf-8'` reads the docs as cp1252.** Pass the encoding. Heredoc'd Python also turns the escape `\n` inside C++ or Python string literals into real newlines (this hit `gpurun.cpp`, `candidate_gpu.py` and this file once). Fix such lines with the Edit tool, or avoid escapes in heredocs (`chr(10)`).
- **`candidate_ref.ADAPTIVE`** is an integer from the environment variable `ACUITY_ADAPTIVE` (default 1: noise floor only). Set `2` for P5 (regional strength), or `0` to reproduce the fixed-strength 60aeb21 algorithm in any benchmark.

- **Never write shader text through Bash heredocs or `sed` with backslash escapes.** The `ui_items` strings contain `\0`. A heredoc'd Python edit once turned `\0` and `\n` into real NUL bytes and newlines inside Acuity.fx. Use the Edit and Write tools. Windows Python and Git Bash also disagree on `/tmp`; use project paths or the scratchpad.
- **D3DCompile warnings show up in the game's ReShade.log.**
  - X4000 ("use of potentially uninitialized variable") came from multiple `return`s; use single-exit functions.
  - X3556 (signed integer divide/modulo) came from int loop counters in the CS tile loads; use `uint`.
- **`native_baselines.compile_fx` is `lru_cache`d by source path and writes `research/native/<stem>_<entry>_<size>_<defines>.hlsl`.** Two different sources with the same file stem (e.g. a copy with prefixed `#define`s in a temp folder) and the same size and `-D` defines overwrite each other's generated HLSL, and a later cache hit then runs the other source. This produced a false 45–181-code compute-vs-pixel difference in the first P18 consistency run. Give variant copies their own stem; never run two shaders with the same stem concurrently at the same size and defines.
- **RGA per-entry failures** used to be cached by `_rti_baseline.py` (only top-level errors were excluded), which made 8 transient Lite HDR failures permanent. Fixed 2026-12-07: entries with an `isa` error are not cached and are counted as errors; the 18 cached failures were purged.
- **Macro parameter names collide with swizzles** (a parameter `x` broke `.x`). Use `dx`/`dy`.
- **Spatial compute was slower** (0.266 vs 0.219 ms at 4K) because of the extra state write and read. `min16float` was slower too. An in-gamut early exit gave no gain. See the rejected table in [README.md](README.md#measured-and-rejected).
- The fullscreen triangle in the harness needs `CullMode NONE`. RGBA8 input clips HDR, so use `GPURUN_FLOAT_INPUT`.
- Benchmark protocol: BSDS **train** for fitting, **val** for selection, and **test** once after freezing. `evaluation_lock.json` and the `test_*`/`validation_*` files are Codex's frozen evidence; do not overwrite them. Write new results under new `claude_*` names.

## In-game testing

The user's test game is *The Blood of Dawnwalker* (D3D12), with ReShade in `D:\the blood of the dawnwalker\The.Blood.of.Dawnwalker-InsaneRamZes\Dawnwalker\Binaries\Win64`. The shader goes in `reshade-shaders\Shaders\Acuity.fx`, and `ReShade.log` is in the same `Win64` folder (check it for compile warnings). Copy a new shader there only after validation and with the user's agreement.
