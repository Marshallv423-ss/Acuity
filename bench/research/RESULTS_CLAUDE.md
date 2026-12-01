# Acuity after the Codex freeze: measured results

This file reports the revision made after Codex's frozen evaluation ([RESULTS.md](RESULTS.md), unchanged). The revision is described in the research log ([README.md](README.md#claude-continuation-after-the-codex-freeze)) and in [METHOD.md](METHOD.md).

The changes:
- a two-sided peak gate that removes halos
- a green-channel slope cue for HQ
- a shared-memory compute pass for temporal mode
- a new Lite tier (`ACUITY_FAST=2`)

All tuning used the BSDS500 validation split. The held-out test split (48 originals × 23 variants, the same frozen protocol as Codex) was evaluated once, after the changes were fixed. Codex's frozen candidate runs in the same harness as `Codex HQ` and `Codex Fast`.

## Phases 5–7: P7 (`6d902f8d`, current default)

P7 makes Strength absolute (regional noise floor only, two passes) and limits the SDR luma shift to the RGB cube, so chroma is never changed. It was selected on train/val and confirmed on the independent Kodak/Urban100 set. The BSDS test split was spent on P5 and not rerun. Measured results (timing, val motion, probes, CGVQD, colour) are in [STATUS.md](STATUS.md#shipping-shader-state). Hypotheses H1–H5 (thin-line support, noise-estimator bias, isotropy, protection operating point, adaptive protection) are in the [research log](README.md), phases 5–7. P5 is retained as `ACUITY_ADAPTIVE=2`, and its held-out results follow.

## Phase 4: adaptive default P5 (`86c3f70d`), held-out results

P5 is the regional strength (3×3 median of the 64 px slope-overlap ratio) plus the per-cell noise floor. It was frozen after val and indep selection. The BSDS test was then run once, natively and image by image (`native_baselines.stack`). Sources:
- [claude_test_p5_spatial.json](claude_test_p5_spatial.json), [family summary](claude_test_p5_summary.json), [paired bootstrap CIs](claude_test_p5_ci.txt)
- [CGVQD full frames](claude_cgvqd_full.json), [visual sheets](figures_p5/)

The family columns are LPIPS, the composite is Codex's selection loss, and dR is detail_rmse.

| | Composite | Sharp Δ (dR) | Blur | Upscale | Noise (low-detail RMSE) | Alias |
|---|---:|---:|---:|---:|---:|---:|
| Acuity HQ P5 | **0.683** | 0.0119 (7.2) | **0.1002** | **0.0809** | 0.1481 (13.8) | 0.1842 |
| Acuity Fast P5 | 0.686 | 0.0118 (7.3) | 0.1016 | 0.0830 | 0.1499 (13.8) | 0.1775 |
| Acuity Lite P5 | 0.698 | 0.0086 (8.4) | 0.1065 | 0.0889 | 0.1531 (13.9) | **0.1711** |
| Acuity HQ fixed | 0.711 | 0.0214 (12.3) | 0.1074 | 0.0847 | **0.1411** (14.6) | 0.1857 |
| Acuity Lite fixed | 0.732 | 0.0161 (14.4) | 0.1147 | 0.0941 | 0.1498 (14.4) | 0.1745 |
| LumaSharpen 0.65 | 0.762 | 0.0256 (12.5) | 0.1195 | 0.1006 | 0.1632 (18.5) | 0.2027 |
| RCAS 1.0 + denoise | 0.772 | 0.0087 (6.2) | 0.1340 | 0.1166 | 0.1733 (16.7) | 0.2112 |
| ReShade CAS / AMD CAS | 0.797 / 0.805 | 0.0270 / 0.0339 | 0.1211 / 0.1181 | 0.1042 / 0.1011 | 0.1747 / 0.1736 | 0.2081 / 0.2067 |
| NIS 0.5 / RCAS 0.2 | 0.989 / 0.959 | 0.1278 / 0.0919 | 0.1022 / 0.1096 | 0.0830 / 0.0965 | 0.1540 / 0.2025 | 0.1725 / 0.2118 |

**HQ P5 − HQ fixed** (paired over 48 images, 95% CI):

| Family | LPIPS | detail_rmse | low_detail_rmse |
|---|---|---|---|
| Sharp | −0.0095 [−0.011, −0.007] | −5.12 [−5.85, −4.40] | −1.19 |
| Blur | −0.0073 [−0.009, −0.006] | +0.11 [−0.01, +0.24] | +0.19 |
| Upscale | −0.0038 [−0.005, −0.003] | +0.26 | +0.13 |
| Noise | **+0.0069** [+0.005, +0.009] | −0.26 | −0.85 |
| Alias | −0.0015 | **+0.71** | +0.13 |

Texture_db (blur/upscale) improves −4.10/−3.17 → −3.81/−2.76.

**Mild cases (LPIPS) are worse than fixed:**

| | Input | HQ P5 | HQ fixed | AMD CAS |
|---|---:|---:|---:|---:|
| blur/mild | 0.0251 | 0.0149 | 0.0092 | 0.0054 |
| blur/taa | 0.0519 | 0.0249 | 0.0170 | 0.0189 |
| upscale/lanczos75 | 0.0730 | 0.0431 | 0.0373 | 0.0466 |

**CGVQD full frames** (1024², 4 frames per clip, mean LPIPS):

| | Input | HQ P5 | HQ fixed | Lite P5 | RCAS 1.0 + dn | LumaSharpen | AMD CAS | ReShade CAS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| XeSS scale (12) | 0.0684 | 0.0648 | 0.0673 | 0.0651 | **0.0637** | 0.0665 | 0.0728 | 0.0719 |
| NPPD spp (4) | 0.1711 | 0.1627 | 0.1612 | 0.1629 | 0.1625 | 0.1627 | 0.1603 | **0.1595** |
| ALSARR shading (4) | **0.1371** | 0.1388 | 0.1404 | 0.1392 | 0.1441 | 0.1577 | 0.1556 | 0.1547 |

On XeSS, every sharpener raises detail_rmse over the input (14.02): P5 16.07, RCAS + denoise 15.36, LumaSharpen 16.43, AMD CAS 17.19. P5 has the lowest low_detail_rmse of the sharpeners (5.58).

**Probes, HQ P5 vs fixed:**
- edge width 1.72 → 1.58 px
- overshoot 0.65% and halo 0 unchanged
- noise gain 1.086 → 1.010

Fast ringing rose 0.056 → 0.082. The 0.26 c/px texture response fell 0.54 → 0.48.

**Motion (test, 60 FPS, 11 sequences, mean MC error, fixed → P5):**
- HQ 17.45 → 17.02
- HQ temporal 16.81 → 16.35
- Fast 16.90 → 16.59

For comparison, input 15.03, LumaSharpen 18.21, RCAS 18.55, AMD CAS 18.97, NIS 19.50. The gain is concentrated in render_noise (36.6 → 31.6); the other sequences are within ±0.4 (pans +0.2). Mean LPIPS is 0.043 vs 0.042. Sources: [claude_test_motion_p5.json](claude_test_motion_p5.json), [claude_test_motion_fixed.json](claude_test_motion_fixed.json).

**Timing (4K):** HQ 0.218 → 0.281 ms, Fast 0.180 → 0.240 ms, Lite 0.062 → 0.103 ms.

The sections below describe the fixed-strength revision `60aeb21` (the `ACUITY_ADAPTIVE=0` path, unchanged).

## Held-out BSDS500 test (native GPU output)

The composite is Codex's selection loss (lower is better), with Input as reference. LPIPS is grouped by degradation family. Competitor rows are Codex's native runs on the identical split. The best competitor setting of each method is shown, chosen by composite among Codex's frozen shortlist; that is a test-set oracle in their favour.

| Setting | Composite ↓ | Sharp ↓ | Blur ↓ | Upscale ↓ | Noise ↓ | Alias ↓ |
|---|---:|---:|---:|---:|---:|---:|
| **Acuity HQ** (default 0.8/0.73) | **0.7115** | 0.0214 | 0.1074 | 0.0847 | 0.1411 | 0.1857 |
| **Acuity Fast** | **0.7161** | 0.0212 | 0.1092 | 0.0866 | 0.1450 | 0.1799 |
| **Acuity Lite** | **0.7321** | 0.0161 | 0.1147 | 0.0941 | 0.1498 | 0.1745 |
| Codex HQ (frozen) | 0.7116 | 0.0220 | 0.1071 | 0.0843 | 0.1402 | 0.1856 |
| Codex Fast (frozen) | 0.7170 | 0.0216 | 0.1090 | 0.0865 | 0.1447 | 0.1798 |
| Original Acuity 0.5 | 0.7274 | 0.0212 | 0.1125 | 0.0901 | 0.1474 | 0.1748 |
| LumaSharpen 0.65/0.035/3/1.0 | 0.7599 | 0.0249 | 0.1203 | 0.1013 | 0.1631 | 0.2030 |
| AdaptiveSharpen 0.25 | 0.7642 | 0.0181 | 0.1266 | 0.1127 | 0.1611 | 0.2088 |
| NIS 0.125 | 0.7714 | 0.0182 | 0.1315 | 0.1106 | 0.1602 | 0.1962 |
| RCAS 1.0 + denoise | 0.7719 | 0.0087 | 0.1340 | 0.1166 | 0.1733 | 0.2112 |
| ReShade CAS 0.0/0.5 | 0.7795 | 0.0076 | 0.1369 | 0.1193 | 0.1761 | 0.2124 |
| AMD CAS 0.0 | 0.8052 | 0.0339 | 0.1181 | 0.1011 | 0.1736 | 0.2067 |

Paired by source, new HQ minus frozen HQ:
- Sharp-image change is lower (better) by 0.0004 to 0.0008 LPIPS.
- Blur, upscale, noise and alias are higher (worse) by 0.0001 to 0.0011 LPIPS.

The composite is unchanged. That small restoration cost buys the halo removal below. Fast improves its composite by 0.0009.

Data: [claude_test_spatial.json](claude_test_spatial.json). Validation selection numbers are in the research log.

## Edges, ringing and noise (native GPU probes)

| Setting | Edge width px | Max overshoot % | Max undershoot % | Ringing RMS % | Halo width px | Luma noise peak |
|---|---:|---:|---:|---:|---:|---:|
| **Acuity HQ** | 1.72 | **0.65** | **0.65** | **0.02** | **0.00** | 1.086× |
| **Acuity Fast** | 1.66 | 1.31 | 1.31 | 0.06 | 0.08 | 1.102× |
| **Acuity Lite** | 1.70 | **0.54** | **0.54** | **0.01** | **0.00** | 1.091× |
| Codex HQ (frozen) | 1.72 | 4.64 | 7.19 | 0.51 | 0.35 | 1.086× |
| Codex Fast (frozen) | 1.66 | 5.33 | 7.15 | 0.33 | 0.19 | 1.102× |
| Original Acuity 0.5 | 1.65 | 1.31 | 1.31 | 0.06 | 0.03 | 1.126× |
| RCAS 1.0 + denoise | 2.04 | 1.31 | 4.36 | 0.45 | 0.33 | 1.377× |
| LumaSharpen 0.65 | 1.91 | 4.36 | 6.78 | 0.54 | 0.46 | 1.448× |
| AdaptiveSharpen 0.25 | 1.75 | 4.36 | 8.71 | 0.75 | 0.65 | 1.337× |
| AMD CAS 0.0 | 1.88 | 4.36 | 10.02 | 0.69 | 0.53 | 1.940× |
| NIS 0.125 | 2.05 | 0.00 | 0.00 | 0.00 | 0.00 | 1.294× |

Input edge width is 2.27 px, so a lower width means a crisper edge. NIS 0.125 has no overshoot because it barely sharpens: 2.05 px versus 1.72 px for HQ. Among settings that restore edges to below 1.9 px, Acuity HQ and Lite have the lowest overshoot, ringing and noise gain.

Data: [claude_test_probes.json](claude_test_probes.json). Competitor rows are from [test_probes.json](test_probes.json).

## Motion stability (60 FPS, 11 test sequences)

Mean motion-compensated flicker, in thousandths of normalized luma. Lower is more stable.

| Mode | Flicker |
|---|---:|
| Input (no filter) | 15.03 |
| **Acuity Lite** | **16.77** |
| **Acuity HQ temporal** | **16.81** |
| **Acuity Fast** | **16.90** |
| **Acuity HQ** | **17.45** |
| Codex HQ temporal / Fast / HQ (frozen) | 16.83 / 16.92 / 17.49 |
| Original Acuity temporal | 17.69 |
| LumaSharpen | 18.21 |
| RCAS | 18.55 |
| AdaptiveSharpen | 18.66 |
| AMD CAS | 18.97 |
| ReShade CAS | 19.03 |
| Original Acuity spatial | 19.13 |
| NIS | 19.50 |

Competitor rows use Codex's texture-gain-matched settings. Per-sequence data: [claude_test_motion.json](claude_test_motion.json) and [claude_test_motion_lite.json](claude_test_motion_lite.json).

## GPU cost (RTX 5070, D3D11, complete technique, median of 5 interleaved runs)

| Setting | 1920×1080 | 3840×2160 | Composite |
|---|---:|---:|---:|
| **Acuity Lite** | **0.0153 ms** | **0.0616 ms** | **0.7321** |
| RCAS 0.2, no denoise | 0.0153 ms | 0.0620 ms | 0.9589 |
| RCAS 1.0 + denoise | 0.0184 ms | 0.0748 ms | 0.7719 |
| LumaSharpen | 0.0189 ms | 0.0767 ms | 0.7599 |
| AMD CAS | 0.0201 ms | 0.0810 ms | 0.8052 |
| Original Acuity | 0.0250 ms | 0.1014 ms | 0.7274 at 0.5 |
| ReShade CAS | 0.0274 ms | 0.1117 ms | 0.7795 |
| NIS | 0.0289 ms | 0.1186 ms | 0.7714 |
| **Acuity Fast** | 0.0429 ms | 0.1752 ms | 0.7161 |
| **Acuity HQ** | 0.0529 ms | 0.2162 ms | **0.7115** |
| **Acuity HQ temporal** | 0.0748 ms | 0.3728 ms | — |
| Codex Fast / HQ / HQ temporal (frozen) | 0.0421 / 0.0558 / 0.0919 ms | 0.1722 / 0.2289 / 0.4864 ms | 0.7170 / 0.7116 / — |
| AdaptiveSharpen | 0.1352 ms | 0.5738 ms | 0.7642 |

Lite matches the fastest competitor, RCAS without its denoiser: 0.0616 vs 0.0620 ms at 4K and equal at 1080p. It is faster than all the others. Both are close to the memory floor of a single full-screen pass: a stripped Lite with compile-time settings measured 0.056 ms, about 10% lower. Lite's derived constants (gain scale, protection, squared grain threshold and margin) are also precomputed in the vertex shader. Against each competitor's best-composite setting, Lite is better on:
- the held-out composite
- blur, upscale, noise and alias LPIPS
- motion stability

It also has lower overshoot than every competitor that sharpens edges noticeably. RCAS with denoise and the half-strength ReShade CAS change already-sharp images less (0.0087 and 0.0076 vs 0.0161 LPIPS), but they also restore much less. HQ remains the best-quality mode. It is 5.5% faster than the frozen HQ, and its temporal mode is 23% faster.

The settings are resolved once per draw in the vertex shader and passed to the pixel shader as constant `nointerpolation` inputs. That alone made Lite 12% faster, and it was the largest remaining overhead in the cheap tier. These refactors were made after the held-out quality runs; they match the same reference mirror within the parity tolerances, so the quality results above still apply.

Data: [claude_timing.json](claude_timing.json).

## Matched sharp-image preservation (held-out test)

RCAS with denoise and half-strength ReShade CAS change already-sharp images less than Acuity's defaults do, because they sharpen less overall. To compare at equal preservation, Acuity strengths were chosen on validation to match their sharp-image LPIPS, then checked once on the test split.

| Setting | Sharp ↓ | Blur ↓ | Upscale ↓ | Noise ↓ | Alias ↓ | Composite ↓ |
|---|---:|---:|---:|---:|---:|---:|
| ReShade CAS 0.0/0.5 | 0.0076 | 0.1369 | 0.1193 | 0.1761 | 0.2124 | 0.7795 |
| RCAS 1.0 + denoise | 0.0087 | 0.1340 | 0.1166 | 0.1733 | 0.2112 | 0.7719 |
| **Acuity Lite 0.5** | **0.0070** | **0.1288** | **0.1082** | **0.1590** | **0.1892** | **0.7407** |
| **Acuity HQ 0.4** | **0.0067** | **0.1289** | **0.1067** | **0.1578** | **0.1995** | **0.7339** |
| Acuity Lite 0.6 | 0.0097 | 0.1236 | 0.1029 | 0.1555 | 0.1838 | 0.7354 |
| Acuity HQ 0.5 | 0.0099 | 0.1226 | 0.1000 | 0.1528 | 0.1952 | 0.7240 |

Lite 0.5 and HQ 0.4 change sharp images less than both competitors and restore more in every degradation family, so they dominate them outright. The sharp-image difference at the defaults is a strength choice, not a weakness. [claude_test_matched.json](claude_test_matched.json)

## Per-family dominance over every competitor setting (held-out test)

Codex's frozen shortlist contains 29 competitor settings: defaults, training-selected, gain-matched and specialist settings of CAS (AMD and ReShade), RCAS, NIS, LumaSharpen and AdaptiveSharpen. For each one, I looked for Acuity settings that are at least as good in all five families (sharp-image change, blur, upscale, noise, alias LPIPS) and strictly better in one.

Acuity settings came from a strength grid of HQ, Fast and Lite, selected on validation, where every competitor setting was dominated. A minimal covering set was then run once on the test split: HQ at 0.2, 0.3 and 0.5, Lite at 1.0 and 1.5, plus the earlier default and matched runs.

- **28 of 29 competitor settings are dominated on the test split in all five families.** This includes NIS 0.5, whose aliasing score beats the defaults; Lite 1.5 dominates it.
- **The remaining setting, RCAS 1.5 + denoise, is a statistical tie on sharp images.** It barely sharpens. Acuity HQ 0.3 changes sharp images by 0.0040 vs 0.0038, with a paired 95% interval of −0.0006 to +0.0008 that includes zero. HQ 0.3 is significantly better on blur (−0.0053 to −0.0075), upscale (−0.0085 to −0.0112), noise (−0.0109 to −0.0143) and alias (−0.0085 to −0.0106).

So for every competitor configuration tested, an Acuity setting is better or statistically tied on every degradation family. [claude_dominance_test.json](claude_dominance_test.json) · [validation search](claude_dominance_val.json) · [covering run](claude_test_cover.json)

## Rendered game footage (Intel CGVQD, 20 aligned pairs, rerun for this revision)

Competitors use Codex's training-selected settings. Acuity HQ 0.4 and Lite 0.5 are the preservation-matched settings chosen on BSDS validation; they were not tuned on this footage. LPIPS is lower-is-better.

| Category | Input | Best Acuity | Best competitor | Notes |
|---|---:|---:|---:|---|
| XeSS input scale (12) | 0.0678 | **0.0623** (HQ 0.4) | 0.0639 (RCAS, ReShade CAS) | Default HQ 0.0653, Fast 0.0649. XeSS output is already sharp, so lighter strength wins. |
| Path-tracing samples per pixel (4) | 0.1297 | **0.1212** (HQ default) | 0.1231 (RCAS) | Lite 0.1214, Fast 0.1218. |
| Adaptive shading budget (4) | **0.1300** | 0.1320 (HQ 0.4) | 0.1349 (ReShade CAS) | No filter beats unfiltered input; these artifacts are not blur. Acuity does the least harm. |

In every category the best-scoring filter is an Acuity setting. Across all 20 pairs at defaults, Acuity Fast (0.0899) is level with RCAS and ReShade CAS (0.0900). For already-sharp game output such as XeSS, use HQ around strength 0.4. [claude_test_rendered.json](claude_test_rendered.json) · [matched settings](claude_test_rendered_matched.json)

## Aliasing

HQ deliberately reduces gain where the slope evidence says the content is not blurred. That protects clean content and is where its blur, upscale and noise lead comes from. Aliased input looks like that clean content to the estimator, so HQ sharpens it less: alias LPIPS is 0.1857 for HQ and 0.1745 for Lite. On validation, raising HQ's low-confidence gain from 0.297 to 0.5 improved alias only from 0.1786 to 0.1761, and it worsened the composite from 0.7156 to 0.7246 through sharp-image changes. That trade was rejected. For heavily aliased games, Lite is the better tier: it beats every competitor on alias at both its default and matched strengths.

## Verification

- **GPU parity.** The ReShade-generated HLSL matches the reference mirror ([candidate_ref.py](../candidate_ref.py)) within Codex's tolerances on 168 spatial cases (HQ, Fast, Lite × SDR, scRGB, PQ, HLG, including NaN/Inf, 1-pixel-wide inputs, presets, extremes and debug views) and five 12-frame temporal sequences through the new compute pass. Worst errors: 1.8e-4 spatial (scRGB), 3e-6 SDR; 1.3e-4 temporal image. [claude_gpu_validation.json](claude_gpu_validation.json)
- **Compilation.** 720 ReShade compilations without diagnostics: D3D9, D3D10, D3D11, D3D12, OpenGL and Vulkan, across all three tiers, temporal on and off, forced compute on and off, and colour spaces 1 to 4. D3D9 output was also compiled with the Windows SDK as ReShade does; SDR pixel shaders use at most 469 ps_3_0 slots. [claude_compile.json](claude_compile.json)
- **Runtime scope.** Runtime was measured on D3D11 and an RTX 5070 only. The ReShade runtime was confirmed in one D3D12 game (a clean compile of the earlier revision). The other APIs are covered by compilation only.

## Open issues

- **Aliasing.** HQ trails Lite on aliased input by design (see Aliasing above); Lite is the recommended tier for aliased games.
- **Rendered game pairs.** Adaptive-shading artifacts are best left unfiltered by every method (see the rendered-footage section above).
- **Fast pans.** These gain little from temporal history (18.29 vs 18.28 spatial at 60 FPS).

## P9 (band term), real-render test at matched intensity

Run once on the frozen shader `532d6059…` ([claude_p9_test.json](claude_p9_test.json); splits in `p9_data.py`). g = mid-band (0.1–0.3 c/px) gain; detail RMSE / LPIPS / oor (excess beyond the reference 3×3 range).

| Family | P9 HQ default | P8 HQ at similar g | Best competitor at similar g |
|---|---|---|---|
| XeSS Bridge | g 1.153: 13.17 / 0.0406 / 2.06 | S2.4, g 1.175: 18.04 / 0.0697 / 2.50 | USM σ1 a0.5, g 1.180: 12.89 / 0.0390 / 2.66 |
| NVIDIA FRUC | g 1.182: 13.60 / 0.0505 / 1.98 | S2.4, g 1.218: 20.93 / 0.1087 / 2.61 | USM σ1 a0.5, g 1.194: 12.67 / 0.0431 / 2.86 |
| Path-traced spp | g 1.103: 31.62 / 0.1653 / 11.53 | S4 (max), g 1.046: 42.22 / 0.2454 / 13.00 | RCAS 0.5, g 1.060: 32.36 / 0.1825 / 13.56 |

Timing, probes, motion and validation: [STATUS.md](STATUS.md), research log phase 9.

### P9 on the independent Kodak/Urban100 set (matched g; [claude_p9_indep.json](claude_p9_indep.json))

| Family | P9 HQ default | Best other at similar g (LPIPS) |
|---|---|---|
| Sharp | g 1.160: 17.01 / 0.0187 / 0.58 | USM σ1 a0.5 g 1.210: 0.0273 (oor 7.05) |
| Noise | g 1.149: 31.16 / 0.1364 / 1.98 | P8 s1.6 g 1.158: 0.1341 (detail 32.66, oor 2.31) |
| Blur | g 1.162: 31.76 / 0.1439 / 0.10 | P8 s0.8 g 1.146: 0.1435 |
| TAA8 | g 1.175: 17.03 / 0.0286 / 0.03 | LumaSharpen 1.25 g 1.207: 0.0181; CAS 0.5 g 1.188: 0.0184 |
| Upscale | g 1.164: 33.92 / 0.0893 / 1.31 | P8 s0.8 g 1.132: 0.0852; LumaSharpen 1.25 g 1.204: 0.0898 |
| Alias | g 1.174: 47.19 / 0.0967 / 0.35 | RCAS 0.5 g 1.144: 0.0851; CAS 0.5 g 1.182: 0.0853 |

## P10 (band term with fine-pattern protection), real-render test ([claude_p10_test.json](claude_p10_test.json))

| Family | P10 HQ default | P9 HQ default | USM σ1 a0.5 |
|---|---|---|---|
| XeSS Bridge | g 1.149: 12.72 / 0.0394 / 1.92 | g 1.153: 13.17 / 0.0406 / 2.06 | g 1.180: 12.89 / 0.0390 / 2.66 |
| NVIDIA FRUC | g 1.181: 13.02 / 0.0492 / 1.81 | g 1.182: 13.60 / 0.0505 / 1.98 | g 1.194: 12.67 / 0.0431 / 2.86 |
| Path-traced spp | g 1.104: 30.45 / 0.1616 / 11.24 | g 1.103: 31.62 / 0.1653 / 11.53 | g 1.216: 41.03 / 0.2452 / 19.64 |

## P11 (band term in Lite), real-render test ([claude_p11_test.json](claude_p11_test.json))

Third use of the real-render test split, the first for Lite. g / detail / LPIPS / oor:

| Family | P11 Lite default | P10 Lite default | P10 Lite S2.0 | Closest competitor in g |
|---|---|---|---|---|
| XeSS Bridge | g 1.118: 12.62 / 0.0365 / 1.55 | g 1.088: 13.18 / 0.0371 / 1.52 | g 1.154: 17.44 / 0.0584 / 1.89 | LumaSharpen 0.65 g 1.125: 12.51 / 0.0379 / 2.36 |
| NVIDIA FRUC | g 1.135: 12.59 / 0.0422 / 1.24 | g 1.095: 12.82 / 0.0430 / 1.21 | g 1.180: 19.38 / 0.0886 / 1.51 | LumaSharpen 0.65 g 1.128: 11.65 / 0.0423 / 2.41 |
| Path-traced spp | g 1.078: 28.86 / 0.1563 / 10.85 | g 1.038: 31.24 / 0.1689 / 11.23 | g 1.076: 38.70 / 0.2030 / 12.41 | RCAS 0.5 g 1.060: 32.36 / 0.1825 / 13.56 |

USM σ1 interpolated to the same g is better on LPIPS on XeSS and FRUC (W4). Indep ([claude_p11_indep.json](claude_p11_indep.json)): sharp and noise better than P10 Lite; TAA8 0.0391 vs 0.0329, upscale and blur slightly worse (W3).

## P11 in-game (Dawnwalker, [claude_p11_ingame.json](claude_p11_ingame.json))

Exact before/after pairs (ReShade `SaveBeforeShot`), 12 cutscene frames, HQ with temporal history, 1280×720 swap chain. Mean g_mid / g_hf / change RMS ×1000: S0.80 1.198 / 1.159 / 2.8; Preset 4 (S1.45) 1.343 / 1.372 / 4.7; S1.63 1.307 / 1.314 / 8.3; S4.00 1.442 / 1.874 / 9.1. Overshoot beyond the input 3×3 range by ≥ 2 codes: ≤ 0.1% of pixels up to S1.63, 0.6% at S4. Different scenes per setting, so the rows are not a matched sweep.

## P11 on Dawnwalker DLSS Balanced vs DLAA, 1440p ([claude_p11_dlss_test.json](claude_p11_dlss_test.json))

Six user-captured scenes, 35 aligned 512² tiles, run once. DLSS Balanced is already close to DLAA (reference/input mid-band amplitude 1.00–1.06), so every sharpener increases the error; the comparison is at matched intensity.

| Method | g_mid | LPIPS | detail RMSE | g_hf | oor |
|---|---|---|---|---|---|
| Input (DLSS Balanced) | 1.000 | 0.0589 | 7.84 | 1.00 | 3.19 |
| P11 HQ S0.4 | 1.098 | 0.0627 | 8.60 | 1.09 | 3.40 |
| P11 HQ S0.8 | 1.181 | 0.0696 | 9.59 | 1.20 | 3.63 |
| P11 Lite S0.8 | 1.130 | 0.0645 | 9.11 | 1.10 | 3.44 |
| P8 HQ S4 | 1.120 | 0.1002 | 12.60 | 1.93 | 4.13 |
| USM σ1 (interp. g 1.20) | 1.20 | 0.0757 | 9.70 | 1.41 | 4.25 |
| LumaSharpen 0.65 | 1.187 | 0.0823 | 9.98 | 1.58 | 4.38 |
| AMD CAS 0.25 | 1.200 | 0.0905 | 10.50 | 1.77 | 4.86 |
| NIS 0.25 | 1.168 | 0.0898 | 11.24 | 1.68 | 4.33 |
| RCAS 0.5 | 1.232 | 0.0978 | 10.77 | 1.86 | 4.99 |

## P11 on FH6 (FSR 4.1.1 vs native TAA, fresh; [claude_p11_fh6_test.json](claude_p11_fh6_test.json))

| Method (test, pooled over 3 clips × 8 frames) | g_mid | LPIPS | detail RMSE | g_hf | oor |
|---|---|---|---|---|---|
| Input | 1.000 | 0.1457 | 14.10 | 1.00 | 2.92 |
| **P11 HQ S0.4** | 1.128 | **0.1420** | 14.59 | 1.20 | 3.18 |
| **P11 HQ S0.8** | 1.214 | **0.1451** | 15.34 | 1.46 | 3.44 |
| P11 Lite S0.8 | 1.162 | 0.1434 | 15.03 | 1.41 | 3.24 |
| P8 HQ S4 | 1.212 | 0.1919 | 20.75 | 2.87 | 3.97 |
| USM σ1 (interp. g 1.20) | 1.20 | 0.1493 | 16.07 | 1.52 | 4.00 |
| AdaptiveSharpen 0.5 | 1.244 | 0.1486 | 16.10 | 1.52 | 4.09 |
| LumaSharpen 1.25 | 1.231 | 0.1636 | 17.91 | 1.92 | 4.98 |
| AMD CAS 0.5 | 1.172 | 0.1630 | 18.03 | 1.83 | 5.15 |
| RCAS 0.5 | 1.154 | 0.1609 | 17.88 | 1.79 | 4.90 |
| NIS 0.25 | 1.153 | 0.1524 | 16.86 | 1.82 | 3.72 |

The reference is native TAA (not supersampled); residual misalignment affects all methods equally.

## P11 on Dawnwalker gameplay frames ([claude_p11_gameplay.json](claude_p11_gameplay.json))

Two gameplay frames with HUD (1280×720, DLSS). The in-game S4 output matches the mirror (corr 0.994–0.995), so the settings were swept offline on the Before frames. Scene mid-band / high-band gain: P11 S0.8 1.13–1.19 / 1.20–1.23, Preset 4 1.19–1.27 / 1.33–1.40, S4 1.23–1.33 / 1.52–1.63; P8 S0.8 1.04 / 1.25, Preset 4 1.06–1.07 / 1.44, S4 1.07–1.08 / 1.78–1.81. P11's default exceeds P8's maximum mid-band gain at lower high-band gain. Pixels overshooting the input 3×3 range by ≥ 2 codes: ≤ 1% for all.

## P11 on the fresh real-render split ([claude_p11_fresh.json](claude_p11_fresh.json))

The 14 CGVQD clips no earlier phase evaluated, frozen after P11 and run once. g / detail / LPIPS / oor:

| Family | P11 HQ default | P8 HQ Strength 4 | Best competitor near the same g |
|---|---|---|---|
| NPPD 8 spp (2) | 1.155: 23.55 / 0.1501 / 2.82 | 1.104: 29.67 / 0.1643 / 3.55 | LumaSharpen 1.25 1.154: 24.91 / 0.1519 / 4.70 |
| ALSARR shading (4) | 1.115: 18.29 / 0.0834 / 0.91 | 1.024: 21.54 / 0.1000 / 0.96 | USM σ1 a0.25 1.100: 18.62 / 0.0872 / 1.57 |
| Gaussian splatting (8) | 1.138: 13.29 / 0.1079 / 2.55 | 1.452: 27.48 / 0.2063 / 7.10 | LumaSharpen 0.65 1.137: 11.71 / 0.0958 / 2.91 |

On Gaussian splatting P11 equals P8 (the regions read as soft) and is worse than USM, LumaSharpen and CAS at matched g (W15).
