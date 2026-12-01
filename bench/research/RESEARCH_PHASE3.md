# Phase 3 research: why HQ under-restores, and the frame-adaptive direction

Status: **analysis only; the shader is unchanged.** This file records the diagnostics and oracle experiments that came after the held-out results in [RESULTS_CLAUDE.md](RESULTS_CLAUDE.md), and the design they point to. Nothing here has been implemented or validated as a shader yet.

## 1. Diagnosed weaknesses of the current HQ

These numbers are per-variant means from the held-out test runs ([claude_test_spatial.json](claude_test_spatial.json) for Acuity, [test_spatial.json](test_spatial.json) for competitors). Validation numbers ([global_oracle.py](../global_oracle.py), 20 val originals) show the same pattern.

- **Under-restoration of texture.** `texture_db` is the band-pass RMS of the output relative to the truth; 0 dB is correct and negative means too soft.

  | Variant | HQ | Input |
  |---|---:|---:|
  | Moderate blur | −4.32 | −6.94 |
  | Severe blur | −10.28 | |
  | Box blur | −6.65 | |
  | bilinear67 | −3.97 | |
  | bilinear50 | −8.17 | |

- **Weaker results than lighter competitors on some variants.** RCAS 0.2 (no denoise) and NIS 0.5 beat HQ on LPIPS for moderate, box and linear blur and for bilinear67/50. On moderate blur: HQ 0.0728, RCAS 0.2 0.0622, NIS 0.0488. The family means hide this; HQ still dominates per family (see RESULTS_CLAUDE.md).
- **Low-contrast detail.** On `low_detail_rmse`, RCAS without denoise and AMD CAS beat HQ on mild blur (1.93 vs 2.62) and TAA (AMD CAS 2.89 vs HQ 3.63).
- **Mild upscales are over-boosted in the mid band.** HQ's `frequency_mid` is *worse than the input*:

  | Variant | HQ | Input | RCAS dn |
  |---|---:|---:|---:|
  | lanczos75 | 0.1043 | 0.0596 | 0.047–0.062 |
  | bicubic77 | 0.1157 | 0.0689 | 0.047–0.062 |
  | bicubic83 | 0.1245 | 0.0564 | 0.047–0.062 |

  On validation, lanczos75 is 0.1025 for HQ vs 0.0609 for the input. The fixed kernel boosts mid frequencies these inputs did not lose.
- **Root cause.** The confidence `saturate((r − 0.2258)/0.3045)` saturates at an overlap ratio r ≈ 0.53, and most blurred content exceeds that. Above saturation the gain is the same for every blur severity. HQ's effective near-band gain is ≤ about 2.5 (strength 0.8 × kN 3.07), while moderate blur wants about 5 (section 2).
- **Strength to keep.** HQ has the best noise robustness of all tested filters (luminance, grain and stochastic noise) and the lowest halo and overshoot. Any redesign must keep this.

## 2. Oracle experiments (BSDS train/val only)

The experiments project the luma residual `truth − input` onto the three 13-tap bands: near N = c − mean(axial d1), diag D, and far F = c − mean(axial d2). They fit least-squares gains under different amounts of side information. MSE is the fidelity target ("restore genuine information").

### 2a. Per-degradation optimal gains differ by more than an order of magnitude

From [oracle_bins.py](../oracle_bins.py), 48 train originals, with output in [claude_oracle_bins.json](claude_oracle_bins.json). Validation gains from global_oracle.py are similar. Single-filter (N, D, F) least-squares gains per variant:

| Variant | Gains (N, D, F) | Residual energy / input |
|---|---|---:|
| mild blur (σ 0.48) | (0.70, −0.06, −0.06) | 0.009 |
| moderate (σ 0.72) | (5.13, −0.77, −0.78) | 0.058 |
| severe (σ 1.15) | (13.9, 1.13, −3.55) | 0.308 |
| linear-light blur | (4.38, −0.5, −0.71) | 0.276 |
| TAA | (1.56, −0.11, −0.35) | 0.123 |
| bilinear50 | (3.1, −1.72, 0.95) | 0.724 |
| bilinear67 | (1.38, −0.66, 0.43) | 0.676 |
| lanczos75 | (1.22, −0.02, −0.34) | 0.756 |
| bicubic83 | (1.09, −0.09, −0.26) | 0.714 |
| noise family (blur + noise) | near gain −0.4 to −1.6, which means smoothing | 0.48–0.85 |
| alias/subpixel | (0.10, −0.16, −0.23) | 0.923 |

The noise/chroma variant has clean luma and behaves like moderate blur. Notes:
- Upscales lose information above the low-resolution Nyquist limit, so no 13-tap linear filter recovers much of it (residual ≥ 0.68).
- If one filter is fitted pooled over *all* families, it does almost nothing: (−0.46, 0.39, 0.16). Noise wants smoothing and blur wants sharpening.

### 2b. Local cues cannot identify severity; frame-level knowledge can

[oracle_cues.py](../oracle_cues.py) used 32 train originals. One binned filter was fitted pooled over sharp, blur and upscale, with bins over local cues. The table shows residual energy relative to the input (lower is better):

| Variant | Per-variant oracle (1 filter) | r (12 bins) | r × span × Nyquist | far/near "spectral position" | r × spectral × span × Nyquist |
|---|---:|---:|---:|---:|---:|
| mild | 0.010 | 0.267 | 0.325 | 0.245 | 0.354 |
| moderate | 0.059 | 0.526 | 0.493 | 0.517 | 0.484 |
| severe | 0.316 | 0.762 | 0.729 | 0.807 | 0.728 |
| linear | 0.262 | 0.608 | 0.578 | 0.603 | 0.573 |
| taa | 0.122 | 0.457 | 0.453 | 0.438 | 0.460 |
| lanczos75 | 0.758 | 0.942 | 0.952 | 0.959 | 0.956 |
| bicubic83 | 0.716 | 0.983 | 0.987 | 1.006 | 0.993 |

The sharp-image mean squared change was 296–361 ×1e−6, which is an RMS of about 0.017–0.019 luma.

Conclusions:
- Adding local cues gives sharply diminishing returns. Every 5×5 cue set leaves most of the gap to the per-variant oracle.
- Within one degradation, binning by local cues adds little over a single filter: moderate 0.052 vs 0.058, severe 0.273 vs 0.308. Exceptions are spatially varying cases (specular 0.216 vs 0.503, luminance noise 0.569 vs 0.703).
- **The dominant missing information is the frame-global degradation severity, not local discrimination.**
- The second-difference cue planned earlier is redundant. Σ|a−b|/Σ(|a|+|b|) = 1 − r exactly, because Σ|a−b| = Σ(|a|+|b|) − 2·Σ_same-sign min(|a|,|b|).

### 2c. Upper bound: per-variant filter with Acuity's limiter, scored perceptually

[global_oracle.py](../global_oracle.py) used 20 val originals. It applies the per-variant LS filter, fitted on the evaluated images themselves (so it is an upper bound), with the p=4 smooth range limiter (margin 0.0068·span) and SetLuma apply. "×1.4" scales the gains by 1.4.

Family means:

| Family | Metric | Input | HQ | Oracle | Oracle ×1.4 |
|---|---|---:|---:|---:|---:|
| blur | LPIPS | 0.1662 | 0.1129 | 0.0945 | **0.0873** |
| blur | detail_rmse | 25.44 | 22.18 | **20.40** | 20.49 |
| blur | texture_db | −6.35 | −3.94 | −3.35 | **−2.74** |
| blur | gradient_rmse | 42.82 | 37.20 | **34.48** | 34.72 |
| upscale | LPIPS | 0.1442 | 0.0872 | 0.0918 | **0.0823** |
| upscale | frequency_mid | 0.1839 | 0.1694 | 0.1279 | **0.1273** |
| noise | LPIPS | 0.1966 | 0.1543 | 0.1573 | 0.1545 |
| noise | low_detail_rmse | 13.35 | 14.55 | **11.90** | 12.23 |
| alias | LPIPS | 0.2124 | **0.1786** | 0.2578 | 0.2964 |

Per variant (LPIPS):

| Variant | HQ | Oracle | Oracle ×1.4 |
|---|---:|---:|---:|
| moderate | 0.0756 | 0.0440 | 0.0405 |
| severe | 0.2787 | 0.1550 | 0.1442 |
| linear | 0.0759 | 0.0477 | 0.0425 |
| TAA | 0.0174 | 0.0111 | 0.0097 |
| mild | 0.0110 | 0.0075 | 0.0065 |
| lanczos75 | 0.0389 | 0.0302 | 0.0228 |
| bicubic83 | 0.0329 | 0.0276 | 0.0205 |

The per-variant filter also fixes the mild-upscale mid-band problem (lanczos75 `frequency_mid` 0.0531 vs HQ 0.1025).

**Where HQ beats the oracle:**
- bilinear67, bicubic58 and anisotropic blur
- mixed blur (spatially varying)
- luminance, grain, specular and JPEG noise
- alias

In these cases HQ's *local* evidence and its perceptual tuning matter. The MSE-optimal response to noise and aliasing is to smooth, which LPIPS penalizes.

Interpretation: knowing the frame's degradation could improve family LPIPS by about 23% on blur (0.1129 → 0.0873) and about 6% on upscale (0.0872 → 0.0823), at ×1.4. But HQ's local evidence, limiter and noise robustness must stay, and the gain should be somewhat above the MSE optimum (×1.4 was better on LPIPS everywhere in blur and upscale).

## 3. Proposed design: frame-adaptive restoration (not implemented)

This is a principled response to the weakness list: it is a blind estimate of the frame's softness, followed by a regularized inverse.

1. **Statistics pass (cheap).** Sample sparsely, for example one 5×5 neighbourhood per 8×8 block, which is 1/64 of pixels. Write per-block sums to a small render target:
   - Σoverlap and Σtotal-variation. The frame-level slope-consistency ratio is TV-weighted, so edges dominate.
   - Band energies Σ N², Σ F².
   - A noise statistic, for example Immerkær's Laplacian MAD on low-gradient pixels.

   Reduce the target to 1×1 with mipmaps (ReShade generates mips for render targets with `MipLevels`).
2. **Temporal smoothing.** Use a persistent 1×1 texture with an EMA and a frame-time half-life of about 0.3–0.5 s, and reset on large scene changes. The global estimate must not flicker.
3. **Main pass.** `AcuityVS` reads the 1×1 statistics once and maps them to band gains with a smooth, low-dimensional formula fitted on BSDS train. It passes the gains as `nointerpolation` inputs, so the per-pixel cost is zero.
   - Verify that ReShade allows `tex2Dfetch` in the VS on every target API.
   - The PS keeps the 13-tap bands, Nyquist protection, the p=4 limiter and the two-sided peak gate. Local evidence could shrink to the Fast 10-triplet estimator or less, which would make HQ cheaper; it currently costs about 0.1 ms at 4K.
4. **Noise.** Estimate noise separately and cap or regularize the gain from it, as a Wiener filter does. Keep the local evidence that gives HQ its noise robustness.

### Risks to test explicitly

- **Content-scale confound.** A frame of mostly smooth content looks "blurred".
- **Sharp HUD or text** over a soft 3D scene pulls the global estimate toward "sharp". Test with synthetic HUD overlays. A TV-weighted mean is more robust than a max.
- **Depth of field and motion blur regions** are intentionally soft.
- **Scene cuts** cause jumps; mixed-severity frames (the blur/mixed variant) also need checking.
- **Cost of the extra passes.** Budget about 0.01 ms at 4K.

### Validation plan (avoid fitting the benchmark)

- Fit only on BSDS **train**, and select on **val**.
- **Independent check before any test run:** use a *new degradation set never used in fitting* on Kodak (`bench/ext/kodak`, 24 images) and Urban100 (`bench/ext/urban100/Urban100_HR`; loader `common.load_urban`). It should cover:
  - Gaussian σ 0.6 / 0.9 / 1.4
  - disc defocus r 1.0 / 1.5
  - linear motion blur
  - scale factors 0.60 / 0.70 / 0.80 with other resamplers
  - area-down + bilinear-up
  - blur + noise combinations
  - a different TAA jitter pattern
- Then run the BSDS test once with the frozen protocol, then CGVQD rendered pairs, motion flicker (including the frame-to-frame jitter of the global estimate), and HUD/mixed-content stress cases.
- Report genuine-information metrics (detail_rmse, low_detail_rmse, texture_db → 0, frequency_mid/high, gradient_rmse, PSNR) alongside LPIPS/DISTS and the composite. A composite win alone is not sufficient.

## 4. Experiment scripts (phase 3)

| Script | What it does |
|---|---|
| [oracle_bins.py](../oracle_bins.py) `[count]` | Per-bin LS restoration on the train split. Prints per-variant oracle and pooled gains; writes `claude_oracle_bins.json`. About 2 minutes. |
| [oracle_cues.py](../oracle_cues.py) `[count]` | Compares local cue sets for one pooled binned filter (table 2b). |
| [global_oracle.py](../global_oracle.py) `count scale...` | Per-variant oracle filter + limiter vs HQ on val, perceptual metrics (table 2c). The run above used `20 1.0 1.4`. |

`oracle_bins.features()` returns the luma bands, span, r (green cue), the Nyquist ratio and the pooled far/near ratio. Reuse it for the next prototype.

## 5. Session 2026-11-30b: regional strength from the overlap ratio (prototype results)

Independent set frozen first: [indep_data.py](../indep_data.py) (SHA-256 `b444c4bd2b01c74fbc362016da6c767fa6943fd562ee6b5df6c444201be95c02`), 24 Kodak + 24 Urban100, 16 variants not used in fitting.

- **Global stats → oracle LS gains is weak** ([global_est.py](../global_est.py), `claude_global_est.json`). Frame statistics (TV-weighted overlap R1, step-2 R2, band-energy ratios, Immerkær noise) predict per-image gains poorly: blur residual 0.68 vs oracle 0.35 vs pooled 0.71 (val). Within-variant spread of R1 (±0.05–0.07) is comparable to the sharp→mild gap (0.317→0.385), and box blur/JPEG have moderate-blur R1 but negative oracle gains. Unbounded linear LS is also too pessimistic because the limiter caps large gains.
- **End-to-end, a strength multiplier works.** HQ strength × m, with m = clamp(1 + k(R − r0), lo, hi) and R = TV-weighted overlap ratio of the frame or region (green, step 1, h+v triplets) ([global_strength.py](../global_strength.py), [eval_global.py](../eval_global.py)). Frame-global, k 4, r0 0.45, lo 0.5, hi 2.5, on the independent set vs HQ:
  - sharp LPIPS 0.0112 → 0.0038, detail_rmse 12.6 → 7.2
  - blur LPIPS 0.1255 → 0.1115, texture_db −5.80 → −5.14, PSNR +0.24
  - upscale LPIPS 0.0852 → 0.0787
  - noise LPIPS 0.1389 → 0.1419 (worse) but low_detail_rmse 14.33 → 13.86 (better)
  - alias LPIPS 0.0940 → 0.0971

  An exp mapping with more gain (B) overshot upscale/alias (detail_rmse worse than input).
- **HUD stress** ([hud_stress.py](../hud_stress.py)): a sharp HUD over about 25% of the frame pulls a frame-global R toward sharp, and the frame-global version becomes worse than HQ (gauss0.9 LPIPS 0.1421 vs HQ 0.1331). A regional estimate (16 px cells at 256 px) gives 0.1103 and changes the HUD less. **Regional is required.**
- **Sampling:** stride-4 sparse sampling aliases with periodic content (alias LPIPS 0.1006 → 0.1055, detail_rmse +2.8). A "rook" pattern (one pixel per row and column of each 8×8 block, columns 0,5,2,7,4,1,6,3) matches dense sampling.
- **Cell size:** larger cells approach frame-global monotonically on uniform images (val blur LPIPS: 32 px 0.1176, 64 px 0.1159, 128 px 0.1150, frame 0.1152). Chosen: **64 px cells** (resolution-independent), bilinear between cell centres.
- **Train tuning (64 px cells, composite):** flat optimum. k 3–5, r0 0.42–0.45 are within 0.002. hi rarely binds (2.0 ≈ 2.5). **Frozen: k 4, r0 0.45, lo 0.5, hi 2.0.**
- **Tiers:** the same multiplier helps Fast and Lite similarly on val (blur LPIPS Fast 0.1262 → 0.1214, Lite 0.1331 → 0.1274; sharp change reduced for all).

### 5b. Shipped as `ACUITY_ADAPTIVE=1` (exact mirror, `candidate_ref.regional_multiplier`)

Shader passes: an RG32F block pass (8×8, rook-sampled) and an R32F cell pass (64×64 → m), then an exact 4-tap bilinear lookup in the main PS or CS. GPU parity is about 2e-7 ([claude_gpu_validation.json](claude_gpu_validation.json)), including odd sizes.

Exact-mirror family means, adaptive vs fixed ([eval_adaptive.py](../eval_adaptive.py); `claude_adaptive_val.json` is 40 val originals, `claude_adaptive_indep.json` is the independent set):

| Set | Family | HQ fixed → adaptive LPIPS | detail_rmse | texture_db | PSNR |
|---|---|---|---|---|---|
| indep | sharp (change) | 0.0112 → 0.0045 | 12.60 → 7.48 | 1.61 → 0.99 | 36.59 → 41.21 |
| indep | blur | 0.1255 → 0.1131 | 29.61 → 29.23 | −5.80 → −5.15 | 29.99 → 30.17 |
| indep | upscale | 0.0852 → 0.0798 | 33.88 → 34.02 | −3.23 → −2.80 | 28.41 → 28.40 |
| indep | noise | 0.1389 → 0.1405 | 31.54 → 31.40 | −3.16 → −3.56 | 28.72 → 28.73 |
| indep | alias | 0.0940 → 0.0991 | 47.11 → 46.91 | −1.87 → −2.05 | 23.79 → 23.82 |
| val | blur | 0.1245 → 0.1159 | 24.10 → 24.08 | −4.17 → −3.80 | 31.74 → 31.77 |
| val | upscale | 0.0984 → 0.0944 | 27.60 → 27.92 | −3.27 → −2.78 | 30.38 → 30.22 |

Fast and Lite follow the same pattern. Val composite (40): HQ 0.7292 → 0.7050, Fast 0.7337 → 0.7088, Lite 0.7502 → 0.7210 (adaptive Lite beats fixed HQ).

Probes (HQ default):
- **Edge (σ 0.7):** width 1.72 → 1.47 px, edge RMSE 4.71 → 3.73%. Overshoot 0.65% and halo 0 are unchanged. Preset 2 ringing is 0.021 → 0.036%.
- **Max luma noise gain:** 1.086 → 1.047.
- **Fast:** overshoot 1.31 → 1.48%.

Regressions and costs to keep in view:
- **Alias:** LPIPS is worse by about 5% on indep, while detail and gradient RMSE are slightly better.
- **Noise:** LPIPS is worse by about 1%, while low_detail_rmse is better.
- **Upscale:** detail_rmse is slightly worse on val (+0.3).

**Low-contrast fine texture is NOT improved** (sinusoid probe, σ 0.78 blur, amplitude ratio vs truth at 0.05/0.10/0.18/0.26/0.36/0.46 cycles/px):

| | 0.05 | 0.10 | 0.18 | 0.26 | 0.36 | 0.46 |
|---|---:|---:|---:|---:|---:|---:|
| Input | 0.98 | 0.86 | 0.67 | 0.44 | 0.22 | 0.10 |
| Fixed | 0.99 | 0.89 | 0.77 | 0.54 | 0.22 | 0.10 |
| Adaptive | 1.03 | 0.89 | 0.77 | 0.48 | 0.22 | 0.10 |

- Protection 0 raises 0.18/0.26 to 0.90/0.68 (fixed), so Nyquist protection is what holds those back.
- 0.36 and 0.46 cycles/px are untouched at any protection, so the limiter and peak gate cap them.
- Periodic fine texture has a low overlap ratio, so the regional estimate calls it "sharp".

This is the open discrimination problem, since texture is locally indistinguishable from aliasing. It is the main target for the next iteration.

### 5c. Final form and cost (same session)

The first shader version (8 rook sites × 5 fetches, plus an exact 4-fetch lookup) cost +0.08 ms at 4K for every tier. Profiling ([_tprobe.py](../_tprobe.py), variants in `bench/_variants/`, 4K Lite):
- block pass about 0.048 ms
- lookup about 0.013 ms
- cell pass about 0.008 ms
- pass overhead about 0.007 ms

The cost was texture-request count, not DRAM bandwidth: a memory-tile-window variant was slower.

Changes:
- `tex2DgatherG`, 2 requests per site instead of 5 (bit-exact)
- 4 sites per block instead of 8 (quality equal on val/indep; 2 sites aliases)
- a hardware-bilinear lookup

Result: +0.046 ms at 4K for HQ and +0.041 for Lite. Final numbers are in §5b (unchanged within ±0.0003 LPIPS) and in the timing table in STATUS.md.

**Motion, 60 fps, val ([claude_val_motion_adaptive.json](claude_val_motion_adaptive.json) vs `_fixed`; this was the 8-site version):**
- Mean MC error: spatial 13.10 → 12.99, temporal 12.51 → 12.47, Fast 12.87 → 12.77.
- render_noise improves (30.3 → 27.5).
- Clean scenarios rise by 0.1–0.3 because more correction is applied to soft content.
- All Acuity modes stay below the best competitor's MC error in every scenario.
- Foliage and thin-geometry spatial LPIPS are worse (0.0368 → 0.0416, 0.0866 → 0.0939).

**HUD stress, final shader mirror (`_hud.log`):**
- Better than fixed HQ on moderate and severe blur and on area-down upscales (gauss0.9 LPIPS 0.1331 → 0.1117).
- Worse on mild cases under a large HUD (gauss0.6 0.0277 → 0.0312, taa8 0.0245 → 0.0283, bilinear80 0.0223 → 0.0248).
- The HUD itself is always changed less.

## 6. Phase 4 (2026-11-30c): severity, texture and noise studies; P5 shipped

Scripts: [exp_p4.py](../exp_p4.py) (parametric HQ prototype with regional knobs), [sev_cues.py](../sev_cues.py), [eval_p4.py](../eval_p4.py), [_hud2.py](../_hud2.py) (HUD stress for prototypes). Selection was on BSDS train (24) and val (20/40). The independent set was used only for confirmation. Results: `claude_sev_cues_train.json`, `claude_p4_msweep_val.json`, `claude_p4eval_{val,indep}.json`, `claude_p5_{val,indep}.json`, `claude_p5_probes.json`, `_p5_*.log`.

### 6a. Texture vs RCAS/CAS: most of their "texture gain" is not genuine

Sinusoid probe (σ 0.78 blur), amplitude/truth at 0.05–0.46 cycles/px:

| Method | 0.05 | 0.10 | 0.18 | 0.26 | 0.36 | 0.46 |
|---|---:|---:|---:|---:|---:|---:|
| Input | 0.98 | 0.86 | 0.67 | 0.44 | 0.22 | 0.10 |
| HQ | 1.03 | 0.89 | 0.77 | 0.48 | 0.22 | 0.10 |
| RCAS 0.2 | 1.03 | 1.04 | 1.03 | 0.87 | 0.59 | 0.30 |
| AMD CAS 0 | 1.00 | 0.95 | 0.84 | 0.65 | 0.39 | 0.21 |
| NIS 0.5 | 0.98 | 0.94 | 0.92 | 0.62 | 0.22 | 0.10 |

RCAS and CAS limit only against [0, 1], not the local range, so they create new extrema.

On real images, relaxing Acuity's protection *loses* genuine information. On val, stability 0 or frequency-selective protection (from far/near ≈ 4cos²(πf)) changes the detail_rmse:

| Family | Shipped | Relaxed |
|---|---:|---:|
| Blur | 22.09 | 22.6 |
| Upscale | 25.6 | 28.7 |
| Alias | 41.3 | 47.8 |

These changes also raise low_detail_rmse, triple the change to sharp images and raise noise gain. Only blur LPIPS improves (0.104 → 0.092). The frozen test agrees: RCAS 0.2 has blur texture_db −2.93 (HQ −4.06) but detail_rmse 24.9 (HQ 23.6) and low_detail_rmse 6.9 (HQ 5.82). **Conclusion: the probe gap is mostly over-amplification by the competitors. The remaining genuine headroom is severity, not texture.**

### 6b. Severity headroom and the estimator

- A uniform-m sweep per variant ([claude_p4_msweep_val.json](claude_p4_msweep_val.json)) gives the LPIPS-optimal multiplier:

  | Variant | Best m |
  |---|---|
  | sharp | 0.25 |
  | mild | 0.75 |
  | TAA, lanczos75, bicubic83 | 1.0 |
  | mixed | 1.5 |
  | moderate | 3 |
  | severe | ≥ 4.5 |
  | box, upscale, alias | prefer low m for detail_rmse |

  With perfect knowledge of the variant, blur LPIPS would be about 0.090 (shipped 0.104). Steeper and exponential mappings reach blur LPIPS 0.096 but worsen detail_rmse and the composite, because box blur, upscales and alias share Gaussian-like R.
- **Within-variant cell R spread (sd ≈ 0.11) equals the sharp→moderate gap.** Much of it is the content's own blur (depth of field): regional m boosts intentionally blurred regions.
  - Even a per-image constant m loses on TAA (0.0240 vs 0.0174 at m = 1), so across-image content confounding remains.
  - Fixed strength is still better on mild, TAA and lanczos75 than any adaptive variant tried. This is the main cost of adaptivity.
- **Cue separability** (frame-level AUC, 48 train images). The alternative cues studied — lap/grad L1/L2, 2×2 checker/grad, d1/d2 energy and edge concentration — are all within ±0.03 of R. **Weighting sites by TV^k is the one clear gain:**

  | Pair | TV¹ | TV⁴ |
  |---|---:|---:|
  | sharp vs TAA | 0.87 | 0.94 |
  | sharp vs lanczos75 | 0.92 | 0.98 |
  | moderate vs severe | 0.94 | 0.98 |
  | moderate vs alias | 0.55 | 0.77 |

  A bounded selector tv⁴/(tv⁴+τ⁴) loses this, so the information is in contrast weighting.
- **TV^k is not HUD-safe.** HUD text is the highest-contrast content. Frame-level or 3×3-summed TV⁴ reaches train composite 0.667–0.671 (shipped 0.690), but HUD-test LPIPS is 0.099–0.116 (shipped 0.084). A 3×3 *median* of TV³ cell ratios is HUD-safe (0.0842) at composite 0.679, but mild cases get worse (TAA 0.0345). Not adopted.
- Frame-level pooling of any kind fails the HUD test (pooled 0.116, cell mean 0.099).

### 6c. Noise floor (adopted)

Per cell, the quietest 8×8 block's mean |2×2 checker| (cue channel) is used. On train it separates the noise variants (median 2–5 8-bit levels) from clean content (≤ 0.9); fully textured sharp cells reach about 4 at p90.

Used as an automatic grain threshold (edge²/(edge² + nf²)), it gives:
- max noise gain 1.047 → 1.01
- indep noise low_detail 13.81 → 13.12
- sharp change down
- blur LPIPS +0.0005–0.001

κ = 1 (train); κ 2–3 costs more blur.

The noise floor cannot replace the local slope evidence. With fixed confidence plus coring, blur and upscale detail improve but LPIPS and the composite get worse (0.70 vs 0.69). The local evidence is HQ's perceptual edge focus.

### 6d. Local evidence with regional strength

With regional m, cheaper local evidence costs little. Train composite:

| Evidence | Composite |
|---|---:|
| 18 triplets | 0.6899 |
| 10 triplets | 0.6918 |
| 6 triplets | 0.6980 |
| 2 triplets | 0.7031 |

Not adopted for HQ, since Fast already covers this point. Lite + adaptive remains the efficiency tier.

### 6e. P5 (shipped as `86c3f70d`): 3×3 median of cell ratios + noise floor

- The block pass adds the |checker| of the two gathered quads and a site count (RGBA32F).
- The cell pass emits (ratio, or the pivot for flat cells; noise floor).
- A new Scale pass takes the 3×3 median of cell ratios (replicated border) and emits (m, noise floor).
- The main pass makes one bilinear fetch, then strength × m and threshold = √(g² + nf²).

The median removes per-cell estimation noise but cannot be moved by a single outlier cell (HUD, DoF). HUD test: 0.0842 (shipped 0.0843).

Exact mirror, HQ (`claude_p5_{val,indep}.json`):

| Set | Family | Fixed | c00150c5 | P5 (LPIPS / detail / low_detail) |
|---|---|---|---|---|
| indep | sharp Δ | 0.0112 / 12.60 / 2.30 | 0.0046 / 7.51 / 1.37 | **0.0038 / 7.01 / 0.98** |
| indep | blur | 0.1255 / 29.61 / 6.16 | 0.1134 / 29.23 / 6.28 | 0.1139 / 29.27 / 6.31 |
| indep | upscale | 0.0852 / 33.88 / 7.22 | 0.0799 / 34.03 / 7.31 | 0.0799 / 33.94 / 7.20 |
| indep | noise | 0.1389 / 31.54 / 14.33 | 0.1405 / 31.39 / 13.81 | 0.1419 / 31.24 / **13.12** |
| indep | alias | 0.0940 / 47.11 / 8.73 | 0.0992 / 47.12 / 8.74 | 0.0990 / 47.02 / 8.60 |

- Val (40) shows the same pattern. Sharp change 0.0184 → 0.0159; noise low_detail 14.47 → 14.02; blur, upscale and noise LPIPS +0.001–0.002 vs c00150c5.
- Fast and Lite follow HQ.
- Probes (`claude_p5_probes.json`), HQ fixed → P5:
  - edge width 1.72 → 1.58, edge RMSE 4.71 → 4.13%
  - overshoot 0.65% and halo 0 unchanged
  - max noise gain 1.086 → 1.010 (Heavy preset 1.139 → 1.025)
- Fast overshoot stays 1.31% (c00150c5: 1.48%), but ringing rises 0.056 → 0.082.
- Texture 0.26 cycles/px: 0.54 → 0.48 (pure sinusoids read as sharp).
- Timing, 4K: HQ 0.281 ms (fixed 0.218, c00150c5 0.271), Lite 0.103 (0.062). Pass overheads dominate at 1080p (HQ 0.079 vs 0.054).

### 6f. Held-out test of P5 (run once after freezing)

The full tables are in [RESULTS_CLAUDE.md](RESULTS_CLAUDE.md#phase-4-adaptive-default-p5-86c3f70d-held-out-results).

- **BSDS test composite:** HQ 0.711 → 0.683, Fast 0.716 → 0.686, Lite 0.732 → 0.698. The best competitor, LumaSharpen, is 0.762.
- **Confirms val/indep:**
  - sharp detail_rmse −5.1
  - blur/upscale LPIPS −0.007/−0.004
  - noise low_detail −0.85
- **Larger on test than on val:**
  - noise LPIPS +0.007
  - alias detail_rmse +0.7
  - mild blur/TAA/lanczos75 worse than fixed
- **CGVQD full frames, XeSS LPIPS:**

  | Input | Fixed | P5 | RCAS + denoise |
  |---:|---:|---:|---:|
  | 0.0684 | 0.0673 | 0.0648 | 0.0637 |

- **Motion MC error:** HQ 17.45 → 17.02, mostly from render_noise.
- **Conclusion:** regional strength plus the noise floor is a net gain, and the remaining loss is concentrated in mild degradations (STATUS next step 1).

### 6g. Mild-case study after the test (train fit, val check; test not reused)

**Diagnosis.**
- On val, the per-image mean m is about right for mild blur (0.84) and TAA (0.98).
- But per-image oracle m is strongly **anti**-correlated with R *within* a variant: corr(log m*, R) ≈ −0.9 for mild, TAA, lanczos75 and moderate.
- So R mixes content smoothness, which needs less strength, with severity, which needs more. The image-level spread of R (±0.07) exceeds the sharp → mild shift (+0.065).

**Scale-relative cue D = R1 − R2** (step-1 minus step-2 overlap ratio): [sev_cues2.py](../sev_cues2.py), [claude_sev_cues2_train.json](claude_sev_cues2_train.json).

| Image-level AUC | D | R |
|---|---:|---:|
| sharp vs TAA | 0.963 | 0.831 |
| sharp vs lanczos75 | 1.000 | 0.899 |
| sharp vs mild blur | 0.759 | 0.704 |

D saturates from moderate to severe (AUC 0.58), so it complements R. A re-blur TV-loss cue behaves the same.

**Strength mapping fitted to the per-image oracle** ([fit_p6.py](../fit_p6.py), [_fit2.py](../_fit2.py); `claude_p6_sweep_{train,val}.json`, `claude_p6_fit2.json`): constant-m sweep with 11 values, per-image Codex loss, direct risk minimisation of m(R, D).

| Val, image level | Loss | Mild blur |
|---|---:|---:|
| Fixed | 0.6515 | 0.304 |
| P5 mapping | 0.6317 | 0.352 |
| Best m(R, D), quadratic [0.5, 3] | 0.6267 | 0.339 |
| Per-image oracle | 0.543 | — |

- The best fit is only −0.8% vs the P5 mapping. Lanczos75 and subpixel aliasing get worse, and mild blur stays worse than fixed.
- **Rejected:** not worth a fourth statistic in the block pass.
- **Conclusion:** blind sharp-vs-mild discrimination is the limiting factor. Mild blur is indistinguishable from soft content at 64 px or whole-image scale with these spatial cues. The remaining lever is temporal (jitter or history consistency), or the user's choice of `ACUITY_ADAPTIVE=0` for mostly-sharp sources.

**Quality-vs-cost frontier:** [figures_p5/frontier.png](figures_p5/frontier.png), from [make_frontier.py](../make_frontier.py). On the test, every adaptive tier dominates every fixed tier and every competitor at equal or lower cost. For example, adaptive Lite (0.103 ms, 0.698) beats fixed HQ (0.218 ms, 0.711).

**P5 cost breakdown at 4K** ([_tprobe2.py](../_tprobe2.py), median of 5 interleaved runs, one session):

| Tier | Fixed | No lookup | Constant lookup | Full |
|---|---:|---:|---:|---:|
| HQ | 0.216 | 0.249 | 0.251 | 0.264 |
| Lite | 0.062 | 0.092 | 0.095 | 0.103 |

So the three stats passes cost about 0.030 ms, the lookup fetch about 0.012 ms and its ALU about 0.003 ms.

**Not pursued:** replacing the per-pixel fetch with rasterizer interpolation over a grid of 64 px quads. The gain is at most 0.012 ms. This is an estimate, not a measurement: diagonal-edge helper lanes would add about 3% to the heavy HQ pass, which cancels about half of the gain.

