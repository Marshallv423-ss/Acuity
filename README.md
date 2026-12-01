# Acuity for ReShade

Acuity restores detail in soft images using the local shape of the luminance signal. It has three tiers, chosen with a preprocessor definition:

- **HQ (default):** pools slope evidence over 21 texels and restores the most.
- **Fast:** uses a separately fitted 13-texel model.
- **Lite:** a 5-texel kernel that costs about as much as the cheapest common sharpeners.

All three use a smooth limit to the local range. HQ and Fast add a soft-peak allowance that opens only on genuine thin lines and dots, so edges stay free of halos. The correction is a pure luminance shift, limited so that each pixel stays inside the RGB cube, so hue and saturation (R−Y, B−Y) are never changed and no chromatic fringes appear.

By default (`ACUITY_ADAPTIVE=1`) every tier measures a **noise floor** for each 64-pixel region, from the quietest 8×8 block's pixel-scale checker energy, and raises the grain threshold to it. Flat noise is then not amplified. HQ and Fast also measure each region's **softness**:
- In soft regions (blur, plain upscaling), they restore at the pixel scale and open the soft-peak allowance for thin lines and dots.
- In regions that read as already sharp, such as DLSS/XeSS/TAA output, they switch to a **mid-band boost** (luma minus a 5×5 blur), limited to the local range and ignoring grain below 3× the noise floor. This puts the gain at the frequencies where a native render actually has more detail, rather than near the pixel scale, where upscaler output is mostly aliasing and reconstruction noise. Sharpening is clearly visible at the default strength.

**Restoration strength is applied as set.**

`ACUITY_ADAPTIVE=2` also scales the strength by regional **softness**, from ×0.5 (already sharp) to ×2 (heavily blurred). This mode matches reference images best on the benchmarks below. On game upscaler output (DLSS, XeSS) it reads the image as sharp and roughly halves the strength, which the native-resolution reference confirms is the most faithful setting. If you want visibly crisper output than native, use mode 1.

On the held-out BSDS500 test (48 images × 23 degradations, run once on the frozen shader), the previous version (P8; the split has since been retired, so the current version was not scored on it) scored 0.695 for HQ overall (lower is better). Fast scores 0.703 and Lite 0.728. Every competitor scores worse: LumaSharpen 0.762, RCAS with denoise 0.772, the original Acuity 0.778, AMD CAS 0.805. Acuity adds no colour error in any test family; every competitor does.

Compared with the original Acuity:
- **Detail error is much lower:** already-sharp images 10.0 vs 24.5, blurred 23.9 vs 26.3, aliased 41.7 vs 45.6.
- **At default settings the original scores better on LPIPS**, because it sharpens harder.
- **At equal sharpening strength**, HQ beats it on both measures for sharp, blurred, upscaled and noisy images. The exception is LPIPS on aliased content, where Lite matches the original.

Noise amplification is 1.03× (fixed strength 1.09×). Mode 2 scored 0.683 on its own test run, because it changes already-sharp images less, but it gives very mild softness less correction.

In 60 FPS motion tests on the held-out test split (11 scenarios), default HQ has the least motion-compensated frame-to-frame error of all methods: 17.0, or 16.5 with history. Fixed strength scores 17.5, LumaSharpen 18.2, RCAS 18.6, AMD CAS 19.0, and the original Acuity 19.1 (17.7 with history). HQ also flickers least. The original has slightly better per-frame LPIPS (0.041 vs 0.043) because it sharpens harder. Lite at fixed strength costs about the same as RCAS (0.065 ms at 4K) and 0.099 ms with the noise floor.

**Real game renders, at matched sharpening intensity.** These numbers come from a held-out test of 19 clips, run once on the frozen shader: XeSS, path-traced, and NVIDIA frame generation, each scored against native or reference frames. Intensity is the mid-band (0.1–0.3 cycles/px) gain.
- **Against the previous version:** at default, HQ sharpens as visibly as the previous version (P8) at Strength 2.4. On XeSS it has much less error (detail 13.2 vs 18.0, LPIPS 0.041 vs 0.070), and less overshoot. On noisy path-traced frames the previous version could not exceed 1.05× even at Strength 4.
- **Against competitors:** CAS, RCAS, NIS, LumaSharpen, AdaptiveSharpen and the original Acuity all score worse at the same intensity. A plain unsharp mask (σ 1) is slightly better on LPIPS on XeSS and frame-generation clips but overshoots more. Acuity is best by far on path-traced noise.
- **Against the input:** every sharpener moves these near-native frames away from the reference. Acuity's correction is the most faithful at a given visible strength.

On already-sharp photographs the default now sharpens visibly too (on purpose).

The main remaining limitation is high-frequency texture near the pixel scale. On blurred gratings Acuity restores less amplitude than CAS or RCAS, because it cannot tell such detail from aliasing in a single frame. Every single-frame cue tested trades one for the other, and so does a temporal cue even with perfect motion ([research log, phase 7](bench/research/README.md)). The regional soft-peak gate adds to this: a blurred grating at 0.26 cycles per pixel reads as sharp, so HQ no longer restores it (0.44 of true amplitude, the same as the input), in exchange for much less overshoot on sharp content. If you know your image is soft, lower Fine-pattern protection to recover more of it. [Results](bench/research/RESULTS_CLAUDE.md) · [Status and open issues](bench/research/STATUS.md)

## Install

Copy [Acuity.fx](Acuity.fx) into a configured ReShade effect directory, reload effects and enable **Acuity Sharpen**. Place it after anti-aliasing, upscaling and tone mapping, and before optional film grain. If an existing ReShade profile loads previous Acuity settings, reset the effect to its defaults.

## Settings

Start with **Custom**, **Restoration strength 0.80** and **Fine-pattern protection 0.73**.
- **Restoration strength** scales the correction (0–4). It is applied as set by default; with `ACUITY_ADAPTIVE=2` it is further multiplied by the regional softness factor (0.5–2).
- **Fine-pattern protection** reduces gain on pixel-scale curvature.
- **Grain protection:** raise it if noise becomes pronounced.
- **Advanced:** extra contrast allowance, a minimum correction allowance and two debug views.

| Preset | Strength | Fine-pattern protection | Extra contrast allowance |
|---|---:|---:|---:|
| Mild softness | 0.55 | 0.62 | 0 |
| Heavy softness | 1.85 | 0.82 | 0 |
| Upscaled (67–77%) | 0.90 | 0.73 | 0.025 |
| Upscaled (50–58%) | 1.45 | 0.73 | 0.012 |
| Noisy image | 0.80 | 0.62 | 0 |

Use the scale presets as starting points for soft upscaling. For a very light touch, use HQ at strength 0.4 or Lite at 0.5. At those settings the fixed-strength version changes already-sharp images less than RCAS or half-strength CAS, and still restores more in every tested family. On game upscaler output, Strength 0.8 gives clearly visible sharpening and 1.6 strong sharpening; you should not need values near 4. Adaptive-shading artifacts scored best unfiltered with every method. For heavily aliased games, prefer Lite (`ACUITY_FAST=2`).

| ReShade preprocessor definition | Effect |
|---|---|
| `ACUITY_FAST=0` | HQ, the 21-texel estimator. This is the default. |
| `ACUITY_FAST=1` | Fast, the 13-texel estimator. |
| `ACUITY_FAST=2` | Lite, the 5-texel kernel. The sliders map onto its scale, so the defaults correspond to strength 0.75 and protection 0.90. No temporal path. |
| `ACUITY_ADAPTIVE=1` | Regional noise floor, plus regional softness for HQ/Fast (soft-peak gate, and the mid-band boost on sharp-reading regions). Two small passes for Lite, three for HQ/Fast. Strength is applied as set. This is the default. `2` also scales strength by regional softness (most faithful to reference images, weaker on game upscaler output). `0` gives the previous version's fixed-strength pixel-scale restoration with no extra passes and no mid-band boost, about 0.09 ms cheaper at 4K for HQ. |
| `ACUITY_TEMPORAL=1` | Enables correction history (D3D11, D3D12, OpenGL 4.3+ and Vulkan). It uses a shared-memory compute pass. The default is `0`, spatial only. |

With history enabled, the temporal slider starts at **0.65**. It trades GPU time and history memory for less flicker in jitter and slow-motion cases. Renderers without compute support use the spatial path.

## GPU timing

Complete technique times on an RTX 5070, measured with D3D11 GPU timestamps on RGBA8 SDR. The competitors in the table were timed in the same session.

| Mode | 1080p | 4K |
|---|---:|---:|
| Lite (default / fixed / mode 2) | 0.030 / 0.016 / 0.031 ms | 0.099 / 0.064 / 0.105 ms |
| Fast (default / fixed / mode 2) | 0.067 / 0.041 / 0.067 ms | 0.254 / 0.166 / 0.255 ms |
| HQ (default / fixed / mode 2) | 0.077 / 0.051 / 0.078 ms | 0.294 / 0.207 / 0.294 ms |
| *Previous version (P8): HQ / Fast default* | *0.067 / 0.057 ms* | *0.257 / 0.211 ms* |
| *RCAS (no denoise / denoise)* | *0.015 / 0.018 ms* | *0.062 / 0.074 ms* |
| *AMD CAS / original Acuity* | *0.020 / 0.025 ms* | *0.081 / 0.102 ms* |

Median of 9 interleaved runs ([timing samples](bench/research/claude_timing_p9_modes.json)). The mid-band term is skipped where a region reads as soft, so its cost depends on content. At 4K the Lite noise floor costs 0.034 ms: 0.015 ms of pass overhead, 0.013 ms of block statistics and 0.007 ms of lookup ([cost ablation](bench/research/claude_cost_noisefloor.json)). In-game on D3D12 at 1440p, ReShade reported 0.170 ms for the previous version's HQ default (0.108 ms in the restore pass). Temporal modes and the other competitors were last timed with P5 ([P5 timing](bench/research/claude_timing_p5.json)): HQ temporal 0.43 ms and AdaptiveSharpen 0.59 ms at 4K.

Runtime was measured on D3D11. Compilation was checked with ReShade's compiler for D3D9, D3D10, D3D11, D3D12, OpenGL and Vulkan. The shader handles SDR, scRGB, PQ and HLG. GPU parity checks cover border pixels, alpha, gamut, frame gaps and setting changes. [GPU validation](bench/research/claude_gpu_validation.json) · [Compilation matrix](bench/research/claude_compile.json)

## Evaluation

- [Current results](bench/research/RESULTS_CLAUDE.md)
- [Codex's frozen evaluation](bench/research/RESULTS.md)
- [Full-resolution comparisons and crops](bench/research/figures)
- [Quality vs GPU cost frontier](bench/research/figures_p5/frontier.png) and [adaptive vs fixed vs competitor crops](bench/research/figures_p5)
- [Temporal comparisons](bench/research/motion)
- [Algorithm](bench/research/METHOD.md)
- [Reproduction instructions](bench/research/REPRODUCE.md)
- [Research log](bench/research/README.md)

Earlier versions are archived for reproducible comparisons: the [original effect](bench/reference/AcuityOriginal.fx) and [Codex's frozen candidate](bench/reference/AcuityCandidate.fx).
