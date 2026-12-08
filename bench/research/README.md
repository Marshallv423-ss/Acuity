# Acuity research log

## Baseline audit

The original workspace has no top-level Git repository. [AcuityOriginal.fx](../reference/AcuityOriginal.fx) is a byte-for-byte copy of the starting shader. Its SHA-256 is `2357085fb39e0ba3b6f6efe80de99fef19354b186d8cee68d55f079cb63392a5`. It includes both spatial kernels and the three-pass correction history. The older [shader mirror](../shader_ref.py), experiments, montages, and tables are retained. Their Kodak and Urban100 subsets count as development evidence for this investigation.

Running the old `final_eval.run` functions reproduced the stored mean LPIPS, SSIM, flicker, noise gain, edge width, and overshoot exactly at the stored precision for all listed settings. [Reproduction output](historical_reproduction.json)

The historical CAS mirror filtered code-value sRGB. The ReShade effect requests a linear sRGB texture view and an sRGB write. The AMD SDK default uses a green-controlled lobe and low-precision approximations. SweetFX's CAS uses per-channel weights and diagonal samples. Both now have separate native runs. AdaptiveSharpen's RG16F intermediate is rounded by D3D11. NIS runs the vendor's tiled compute shader with `NVSharpenUpdateConfig`. RCAS runs the SDK with and without its compile-time denoiser. LumaSharpen uses its original ReShade effect, with the four native sampling patterns available to the sweep.

On four historical Kodak blur inputs, the interior GPU–mirror mean absolute RGB difference in units of one SDR code was 0.000008 for original Acuity, 0.00034 for LumaSharpen and 0.013 for AdaptiveSharpen before rounding. RCAS differed by 0.15 code before rounding, with rare differences up to 12.5 codes. NIS's mean difference was 0.006 codes before rounding and exactly zero after rounding on this sample. The new comparisons use shader output directly. [AMD CAS](https://github.com/GPUOpen-Effects/FidelityFX-CAS/tree/9fabcc9a2c45f958aff55ddfda337e74ef894b7f), [AMD FSR1](https://github.com/GPUOpen-Effects/FidelityFX-FSR/tree/a21ffb8f6c13233ba336352bdff293894c706575), [NVIDIA NIS](https://github.com/NVIDIAGameWorks/NVIDIAImageScaling/tree/35e13ba316c98eeecf16f37eae70ce88019911f6), [SweetFX](https://github.com/CeeJayDK/SweetFX/tree/93ddf39b357f5da534ed6d34ba4ec8cc7dcfa361/Shaders/SweetFX), [AdaptiveSharpen](https://github.com/crosire/reshade-shaders/blob/bcb5ba54199f4455026dd8ba66dc1b74461d3152/Shaders/AdaptiveSharpen.fx)

The first native validation pass covered 23 degradations over 12 BSDS validation originals. The original default scored 0.0830 LPIPS on the blur family and 0.0631 on sharp originals. LumaSharpen scored 0.1084 and 0.0236 respectively. On those same images, the original default increased blur-family gradient RMSE from the best tested default's 33.54 to 38.43 in thousandths of code-value luma. Perceptual and pixel-aligned metrics can disagree about the benefit of a stronger response. [Per-image output](validation_baselines.json), [distributions and confidence intervals](validation_baselines_summary.json)

## Spatial experiments

Cycle 1 fitted seven models using 40 BSDS training originals and 16 validation originals. The loss used LPIPS, code-space RGB error and luma-gradient error with stronger emphasis on sharp-input preservation. Every model converged to weak sharpening. The fixed kernel restored slightly more than the center-based two-scale, direction-weighted, and gamut-preserving candidates under this loss. Peak expansion and conditional shrinkage did little at these learned gains. The lowest aggregate validation risk belonged to unchanged input, so this weighting was unsuitable as the primary selection criterion. [Cycle 1](spatial_cycle1.json)

Cycle 2 used 64 training originals, 20 validation originals and a stronger perceptual term. It added gradient overlap as a blur cue. For neighboring signed differences `a` and `b`, `max(0, |a+b| - |a-b|)` measures how much a monotone transition is distributed across both differences. Isolated steps and sign reversals have zero overlap. Normalizing accumulated overlap by total variation makes it contrast-independent. The trial compared sparse 9- and 13-tap supports with the full 3×3 pool of central differences, which touches 21 input pixels. The pooled version is named `overlap25` in the experiment data after its 5×5 bounding square.

| Validation setting | Sharp LPIPS | Blur LPIPS | Upscale LPIPS | Noise LPIPS | Alias LPIPS |
|---|---|---|---|---|---|
| Original 0.65 | 0.0354 | 0.0933 | 0.0815 | 0.1251 | 0.1628 |
| Fixed 13-tap fit | 0.0338 | 0.0937 | 0.0816 | 0.1257 | 0.1651 |
| Sparse overlap, 13 taps | 0.0324 | 0.0910 | 0.0779 | 0.1202 | 0.1697 |
| Sparse overlap, 9 taps | 0.0261 | 0.0947 | 0.0890 | 0.1256 | 0.1704 |
| Pooled overlap, 21 taps | 0.0318 | 0.0907 | 0.0740 | 0.1158 | 0.1748 |

The overlap models merit further testing. The pooled estimator helped upscaling and noise, and the original was stronger on the aliased category. Conditional shrinkage learned a negligible response in Cycle 2. The original remains the production file at this checkpoint. [Cycle 2](spatial_cycle2.json)

## Data and resumption

BSDS500's official train and validation sets contain 200 and 100 originals. Their subsets are selected by deterministic hash before degradation. The 200-image test split is reserved for evaluation after the architecture, settings and baseline selection have been frozen. The archived data is used for research and is outside the shader deliverable. The benchmark also has Intel's Dock demonstration pair reserved for external rendering validation. It contains one 1024×1024, 30 FPS rendered scene in paired compressed clips. It represents a single renderer and scene. [BSDS500 source and terms](https://www2.eecs.berkeley.edu/Research/Projects/CS/vision/grouping/resources.html), [CGVQM+D demo](https://github.com/IntelLabs/cgvqm/tree/c4f1222c978e2c853609cf38d240920cfb92d15e/media)

Run these commands from the `bench` directory. The local environment has Windows, Python 3.12, CUDA PyTorch, D3D11 GPU access, MSVC and the ReShade FX compiler. Optional metric dependencies are installed in `ext/metrics`.

```powershell
python -m pip install --target ext/metrics --no-deps dists-pytorch==0.1 pytorch-msssim==1.0.0
python prepare_restoration_data.py --split train val --dock
cmd /d /c gpu\build.bat
python benchmark_spatial.py --split val --count 12 --output research/validation_baselines.json
python benchmark_spatial.py --split train --count 12 --core --no-dists --sweep --output research/training_native_sweep.json
python fit_spatial.py --steps 480 --train-count 64 --val-count 20 --sharp-weight 0.18 --perceptual-weight 0.64 --models fixed13 scale13 peaks13 shrink13 overlap13 overlap9 overlap25 --output research/spatial_cycle2.json
```

## Final ablations and freeze

Cycle 3 fitted 80 training originals and evaluated 20 validation originals. Each row uses its own fit and the same validation cases.

| Validation model | Sharp LPIPS ↓ | Blur ↓ | Upscale ↓ | Noise ↓ | Alias ↓ |
|---|---:|---:|---:|---:|---:|
| Sparse overlap, 13 texels | 0.0335 | 0.0905 | 0.0763 | 0.1184 | 0.1691 |
| Sparse with extra bands | 0.0329 | 0.0921 | 0.0779 | 0.1196 | 0.1693 |
| Pooled overlap, 21 texels | 0.0337 | 0.0899 | 0.0727 | 0.1145 | 0.1749 |
| Pooled with extra bands | 0.0346 | 0.0897 | 0.0743 | 0.1157 | 0.1759 |
| Pooled with signed peak allowance | 0.0337 | 0.0898 | 0.0727 | 0.1145 | 0.1749 |
| Pooled with signal-strength division removed | 0.0337 | 0.0899 | 0.0728 | 0.1146 | 0.1750 |

The divisions and filter terms were retained only where the validation groups justified them. HQ uses the lighter pooled model and Fast uses the separately fitted sparse model. At the selected 0.80 strength and 0.73 fine-pattern protection, Acuity HQ scored 0.7162 on the native composite validation loss versus 0.7318 for the training-selected original. The original retained an advantage on aliased input. [Cycle 3](spatial_cycle3.json) · [Native validation](validation_selected.json) · [Frozen operating points](validation_shortlist_roles.json)

The optional temporal path was selected after trials with different rejection and retention strategies on known motion and change boundaries. It uses neighborhood rejection, frame-time weighting and state tags for frame and settings changes. [Original temporal study](temporal_cycle1.json) · [Candidate temporal study](temporal_cycle2.json)

ReShade generated 128 compilation artifacts without diagnostics. D3D11 passed 112 spatial cases and five two-pass sequences with matched numerical reference output. In a targeted SDR check, all 48,180 alpha code values were equal. Float representations differed by at most 5.96e−8. The confidence debug view agreed within one FP16 quantization step at the top of its range. [Compilation checks](candidate_compile.json) · [GPU validation](candidate_gpu_validation.json)

The evaluation lock was written before opening held-out inputs. Two Windows harness repairs changed progress output to ASCII and corrected the CGVQD archive member path. The shader, selected settings, split, variants and metric calculations kept their frozen definitions. [Evaluation lock](evaluation_lock.json) · [Reproduction instructions](REPRODUCE.md)

## Claude continuation (after the Codex freeze)

The review reproduced Codex's validation composite (HQ 0.7162) and probe values (4.64% overshoot, 7.19% undershoot) exactly with a torch harness ([exp_spatial.py](../exp_spatial.py)), and its 4K timings (HQ 0.229 ms, original 0.101 ms) with [perf_probe.py](../perf_probe.py). All tuning below used the BSDS validation split only. The test split was evaluated once, after the changes were frozen. Codex's [frozen candidate](../reference/AcuityCandidate.fx) remains selectable in the benchmarks as `Codex HQ` and `Codex Fast` for paired comparisons.

### Kept

- **Two-sided peak gate.** Nearly all HQ/Fast halo came from the confidence-weighted soft-peak allowance `peak · confidence · |F|`. Pixels on the plateau next to a sharp edge tie with the 3x3 maximum, so a one-sided extremum test (tried first) barely helped (4.36% / 6.41%). The allowance now opens only where the centre rises above, or dips below, both neighbours along an axis or diagonal, which thin lines and dots do and edge shoulders never do: `saturate(max_dir(c - max(pair)) / (0.3 · contrast))`. Validation: HQ overshoot/undershoot 4.64/7.19% -> 0.65/0.65%, ringing 0.51 -> 0.02, halo width 0.35 -> 0 px, edge width unchanged (1.72 px), composite 0.7162 -> 0.7151 (gate alone). Fast 5.33/7.15% -> 1.31/1.31%, composite 0.7204 -> 0.7195.
- **Green-channel slope cue for HQ.** The overlap ratio is scale-free, so it does not need luma. Computing it on green code values (perceptual luma for scRGB) removes 8 dot products: validation composite 0.7151 -> 0.7156, every family within 0.0005 LPIPS. The overlap term is evaluated as `min(|a|,|b|)` for same-signed slopes, which equals half of Codex's `max(0, |a+b|-|a-b|)` exactly.
- **Shared-memory compute pass for temporal mode.** The 18 HQ triplets are exactly the horizontal and vertical triplets centred on the nine texels of the 3x3 block, so a 16x16 workgroup can load its 20x20 neighbourhood once, form luma, cue and both triplet terms once per texel, and box-sum them. The result matches the pixel path within FP rounding. HQ temporal at 4K: 0.487 -> 0.374 ms.
- **Lite tier (`ACUITY_FAST=2`).** A 5-texel Laplacian with the original Nyquist protection and a smooth range limit, additive luma shift in SDR. Shared sliders map to its own scale (strength x 0.9375, protection + 0.17). On validation the 9-texel original kernel scored 0.7322 to 0.7336 and the 5-texel version 0.7349 to 0.7351, at a lower cost. Additive SDR apply was both faster (0.081 -> 0.073 ms) and no worse on the composite than the gamut-preserving apply.

### Measured and rejected

| Idea | Result |
|---|---|
| Spatial mode through the shared-memory compute pass | 0.266 ms vs 0.219 ms pixel path at 4K. The ALU saving is real but the extra R32U state write and read in the apply pass more than doubles memory traffic. Kept only for temporal mode, which needs the state anyway (`ACUITY_COMPUTE=1` forces it for testing). |
| `min16float` evidence | 0.273 ms vs 0.218 ms (conversion overhead on this driver). |
| Precomputed shared neighbour differences | No change; the compiler already shares them. |
| Unclamped integer coordinates | 0.003 ms saving, not worth wrong borders. |
| In-gamut early exit in `AcuitySetLuma` | No measurable gain; reverted. |
| Evidence on the 3x3 only (6 triplets) | Validation composite 0.7283 vs 0.7156. |
| No evidence (fixed confidence) | 0.762 to 0.787. The slope evidence is what makes HQ good. |
| Sparse (Fast) triplets with HQ fit | 0.7194. |
| Capping pixel-scale gain at strength 1; edge-directed (tangential-suppressed) kernel; mid-band extra strength; softer limiter knees | Each traded restoration for stability at the same slope; none reduced flicker or jaggedness at matched edge crispness. |

### Cost breakdown (HQ pixel path, 4K, RTX 5070)

HQ is ALU-bound: 389 DXBC instructions vs 157 for the original. Removing the slope evidence saves 0.097 ms, and replacing the 21 luma dot products with green saves 0.05 ms. The gamut-preserving apply costs about 0.013 ms.

Results: [RESULTS_CLAUDE.md](RESULTS_CLAUDE.md).

### Late performance work

- **Settings resolved in the vertex shader.** Preset selection and clamping were evaluated for every pixel. `AcuityVS` now resolves them once and passes them as `nointerpolation` `TEXCOORD1/2` inputs. At 4K: Lite 0.074 -> 0.066 ms, HQ -2%, Fast -4%. The compute path still resolves them per thread.
- **Lite grain gate as a coherent `[branch]`:** 0.066 -> 0.062 ms, tying RCAS without its denoiser. A branchless gate was slower for HQ and Fast, so they keep their `[branch]`.
- **Harness fixes this required.** The runner now compiles the effect's own vertex shader (`GPURUN_EFFECT_VS=F__AcuityVS`) and binds the constant buffer to the vertex stage too. `native_baselines.compile_fx` forwards `TEXCOORD1/2` when a pixel shader reads them. Before the constant-buffer fix, an intermediate timing run saw zeroed settings in the vertex shader; that run was discarded and every timing was repeated.

## Phase 3 (Claude)

Diagnostics of HQ's remaining weaknesses and oracle least-squares experiments are recorded in [RESEARCH_PHASE3.md](RESEARCH_PHASE3.md). Optimal restoration varies more than 10× with degradation severity; local 5×5 cues cannot identify the severity, but a frame-global filter choice can. **Implemented (2026-11-30b): regional strength (`ACUITY_ADAPTIVE=1`).** Strength is multiplied by m = clamp(1 + 4(R − 0.45), 0.5, 2.0), where R is the TV-weighted slope-overlap ratio of a 64 px cell (two small passes, bilinear between cells). See [METHOD.md](METHOD.md#regional-strength-acuity_adaptive1-default) and [RESEARCH_PHASE3.md §5](RESEARCH_PHASE3.md).

Measured and rejected along the way:
- Predicting the per-image least-squares band gains from frame statistics: they are only weakly predictive, because content and degradation are confounded.
- Exponential and steeper mappings: they overshoot upscale and alias.
- A frame-global estimate: a HUD breaks it.
- Stride-4 sparse sampling: it aliases with periodic content.

Status and next steps: [STATUS.md](STATUS.md).

## Phase 4 (Claude): severity cues, noise floor, held-out test

Details: [RESEARCH_PHASE3.md §6](RESEARCH_PHASE3.md). **Shipped P5 (`86c3f70d`):**
- a 3×3 median of the cell ratio
- a per-cell noise floor (min over blocks of the 2×2 checker energy) added to the grain threshold
- a third stats pass

On BSDS test, HQ composite went 0.711 (fixed) → 0.683, and sharp-image detail_rmse 12.3 → 7.2. The costs were noise LPIPS +0.007 and mild cases worse than fixed. See [STATUS.md](STATUS.md).

Measured and rejected:

| Idea | Result |
|---|---|
| TV^k-weighted cell ratio (k = 3, 4) | Better severity AUC (sharp vs TAA 0.87 → 0.94), but HUD stress LPIPS 0.099–0.116 vs 0.084 |
| Frame-level pooling of R | Fails the HUD test |
| Exponential or steeper m mapping | Worse detail_rmse on upscale and alias |
| Per-image constant m | Still loses on TAA: the confound is between images, not within them |
| Relaxing Nyquist protection or removing the slope evidence for texture | RCAS/CAS's texture "gain" is over-amplification; detail and low-detail RMSE got worse |
| Native atlas batches for regional modes | Statistics mixed across tiles (error up to 0.079); replaced by `native_baselines.stack()` |
| Scale-relative cue D = R1 − R2 for the strength mapping (fitted on train) | Image AUC sharp vs TAA 0.96 (R 0.83), but the fitted m(R, D) is only −0.8% val loss vs P5 and mild blur is still worse than fixed (RESEARCH_PHASE3 §6g) |
| Wider regional median (5×5, 7×7, 9×9 cells instead of 3×3) | Val mild blur 0.0194 → 0.0188/0.0185/0.0185 and TAA 0.0277 → 0.0271; frame-global (0.0168) is better but fails the HUD test. Gain too small for the cost (`_wide.py`) |
| Cap m > 1 unless D = R1 − R2 indicates blur: m = min(P5, max(1, 1 + 29(D − 0.161))), fitted on train | Train loss 0.6113 → 0.6090; val 0.6317 → 0.6321 (no gain), mild blur 0.352 → 0.348 (fixed 0.304). `_cap.py` |

## Phase 5 (Claude): absolute strength (P6)

In Dawnwalker (DLSS + frame generation), the user saw no difference on vs off at Strength 3. On that output P5's m was 0.5 in every cell, so Strength 3 acted as 1.5. The CGVQD sweep shows that m ≈ 0.5 is the most faithful to native rendering, but the user asked for visible sharpening. **P6** makes `ACUITY_ADAPTIVE=1` the noise floor only, with Strength applied as set (two passes). P5 stays available as `ACUITY_ADAPTIVE=2`, and the Strength maximum is now 4. Selected on val and indep only; the BSDS test set was already spent on P5.

| Idea | Result |
|---|---|
| Relative m (m divided by its frame mean, clamped 0.5–2), so Strength is the frame average | Val no better than the noise floor alone (sharp LPIPS 0.0239 vs 0.0219; other families within 0.001). Rejected for complexity (`_p6eval.py`, `claude_p6_val.json`) |
| Mode 1 cell pass with 16 `tex2DgatherR` over an R32F block-mean texture instead of 64 fetches | Kept (simpler, exact), but saves under 0.002 ms. The stats overhead (+0.04 ms at 4K, +0.014 at 1080p) is mostly the block pass and the per-pixel lookup |
| Relative m^0.5 | Sharp LPIPS 0.0227 vs 0.0219; other families within 0.0004 (`claude_p6b_val.json`) |

## Phase 6 (Claude): colour audit (P7)

On the held-out results, HQ and Fast raised chroma error (R−Y, B−Y) above the input and above AMD CAS on upscale and alias. A pure luma shift cannot change that metric, so all of it came from `AcuitySetLuma` compressing chroma when the target luma left the RGB cube. **P7** limits the shift to the cube instead (`AcuityShift`, every SDR tier):

| Val (BSDS), HQ | LPIPS compress → clamp | detail_rmse | chroma_rmse |
|---|---|---|---|
| sharp | 0.0219 → 0.0203 | 11.83 → 11.44 | 5.56 → 0.005 |
| upscale | 0.1003 → 0.1001 | 27.63 → 27.56 | 5.21 → 3.54 (input 3.54) |
| alias | 0.2022 → 0.2010 | 42.90 → 42.82 | 8.99 → 6.91 (input 6.91) |

Every family on val (all tiers) and on indep (Kodak/Urban100, all tiers) was equal or better on LPIPS. Sources: `claude_gamut_val.json`, `claude_gamut2_{val,indep}.json`. Lite used per-channel saturation before; it now uses the same limited shift (val sharp chroma 1.07 → 0.005).

## Phase 7 (Claude): hypothesis round on P7 (all mirror experiments: train to select, val + indep to confirm)

Measured motion on val for P7, 60 FPS, 11 scenarios (`claude_val_motion_{p7,mode2,fixed}.json`):

| Method | MC error | Flicker | LPIPS |
|---|---:|---:|---:|
| Input | 11.39 | 14.34 | 0.093 |
| P7 HQ spatial / temporal | 12.83 / 12.28 | 15.03 / 14.46 | 0.046 / 0.046 |
| Mode 2 HQ spatial / temporal | 12.91 / 12.27 | 14.99 / 14.32 | 0.044 / 0.045 |
| Fixed HQ spatial | 13.10 | 15.28 | 0.045 |
| AMD CAS / RCAS | 14.28 / 14.75 | 16.58 / 17.01 | 0.052 / 0.049 |
| Original Acuity spatial / temporal | 14.72 / 13.64 | 17.23 / 16.05 | 0.043 / 0.042 |

Every Acuity mode beats every competitor and the original on stability. The original has the best per-frame motion LPIPS (stronger sharpening). That is the stability trade, not hidden.

| Hypothesis | Test | Result |
|---|---|---|
| **H1** Grain support (central-difference gradient) is zero at ridge/dot centres, so thin lines are suppressed under a grain threshold; add the Laplacian: E² = g² + (β·lap)² | β ∈ {0, 0.5, 1, 2}, HQ and Lite, train (`_h1.py`, `claude_h1_train.json`) | Acts as a gain increase. Blur LPIPS −0.001; sharp +0.0012 LPIPS and +0.35 detail; noise low-detail +0.5. No net gain. **Rejected** |
| **H2** Min over 64 block means is biased low (~0.35–0.4× for white noise) and noisy; pool 2×2 or 4×4 blocks before the minimum | Each estimator at its best κ (`_h2.py`, `claude_h2_train.json`) | All lie on the same trade-off curve as κ alone (e.g. pooled 2×2 at κ 0.5 ≈ shipping at κ 1, within ±0.0003 LPIPS per family). The bias is a stable scale that κ absorbs. **Rejected** (no benefit for the complexity) |
| **H3** Directional bias of the kernels | Rotated gratings, 5 frequencies × 7 angles × 2 contrasts × 2 blurs, vs RCAS/CAS (`_h3.py`, `claude_h3_isotropy.json`) | Max/min over angle ≤ 1.09 for f ≤ 0.22 c/px in every tier, like RCAS/CAS. The larger ratios at f ≥ 0.30 are present in the 8-bit input. **No redesign needed.** It also quantified the HF gap: at contrast 0.036, σ 0.78, f 0.30, HQ restores 0.29–0.37 of the true amplitude vs RCAS 0.40–0.45 and CAS 0.47–0.57 |
| **H4** Fine-pattern protection operating point after P6/P7 | Protection 0.45–0.85, HQ and Lite, train (`_h4.py`) | 0.73 is still the balance point. Lowering it recovers genuine blur detail (HQ 0.45: blur LPIPS 0.1027 → 0.0913, detail 19.87 → 19.51), but sharp detail goes 10.4 → 16.0. The protection is the local already-sharp detector |
| **H5** Relax protection only in regions measured as soft: × clamp(1 − γ(m − 1)), Strength absolute | γ ∈ {0, 0.3, 0.6, 1}, train; γ ∈ {0.3, 0.6}, val (3 tiers) and indep (`_h5.py`, `claude_h5_*.json`) | Beats global protection at equal blur gain (sharp detail 10.54 vs 13.23 on train). On val/indep HQ γ 0.6: blur LPIPS −0.008 and detail −0.35/−0.49; upscale LPIPS −0.006 but detail +0.06/+0.15; alias LPIPS +0.002 and detail +0.7/+0.5. A perceptual-for-fidelity trade on upscale and alias, plus the third pass. **Rejected under the fidelity-first criterion** |

**Conclusion of the round.** The remaining high-frequency gap vs CAS/RCAS lies on one trade-off curve. Near-Nyquist detail in blurred content and aliasing / already-sharp texture are not separable by any local (H1, H4) or regional (H5, phase 4 §6g) single-frame cue tested. That is the information limit of blind single-frame restoration. A temporal cue (aliasing changes under sub-pixel motion, real texture moves coherently) is the remaining untested discriminator. It needs motion correspondence that the generic ReShade path does not provide.

### H6: temporal predictability as the aliasing discriminator (oracle)

**Hypothesis.** Detail below Nyquist is predictable from the previous frame under sub-pixel motion; aliasing and noise are not. Relaxing fine-pattern protection where HF is predictable should then recover genuine HF without amplifying aliasing.

**Setup.** Oracle with the true motion from `temporal_data` (`warp_previous`):
- c = E_cur² / (E_cur² + 4·E_res²), where E is the local HF energy and the residual is current minus the previous frame warped bicubically.
- Protection is scaled by 1 − γc.
- Files: `_h6.py`, `claude_h6_oracle.json`; controls in `_h6b.py`, `claude_h6_controls.json`.

**Result.** It is falsified, even with oracle motion.
- On blurred sequences the cue is no better than a uniform relaxation with the same mean (HQ detail error): pan 11.87 vs 12.00; foliage 28.21 vs 28.06; thin geometry 23.92 vs 23.81.
- With already-sharp input it is worse than uniform: pan 19.65 vs 18.46, against 11.46 for unrelaxed P7.
- The apparent gain is H4's severity effect. Real sharp detail is predictable too, so the cue cannot say whether more correction is needed.
- No practical motion estimator can beat its own oracle, so the temporal route is closed for this decision.
- The HF trade-off is governed by blur severity, which single frames estimate only ambiguously (phase 4 §6g). Users who know their content is soft can lower Fine-pattern protection.

### P7 held-out test and equivalent-strength comparison with the original

**BSDS test** (48 × 23, frozen SHA in `claude_test_p7_frozen_sha.txt`, second use of the split after P5, no tuning afterwards; `claude_test_p7_spatial.json`, `claude_test_p7_summary.json`):
- Composite: HQ 0.698, Fast 0.704, Lite 0.728. Fixed P7: 0.699 / 0.707 / 0.731.
- Competitors: LumaSharpen 0.762, RCAS + denoise 0.772, original Acuity 0.778, ReShade CAS 0.797, AMD CAS 0.805, RCAS 0.959, NIS 0.989.
- Chroma_rmse added by Acuity: 0 in every family (output = input). Competitors add up to +9 (RCAS) and +5.8 (CAS on sharp).

**vs the original at default settings.** Detail error is much better: blur 23.7 vs 26.3, upscale 26.9 vs 29.4, alias 41.7 vs 45.6, sharp 11.0 vs 24.5. The original has better LPIPS (blur 0.093 vs 0.109) because it sharpens harder; its texture_db sits closer to 0 while its detail error is higher.

**Equivalent strength** (val, `_h7.py`, `claude_h7_val.json`). P7 HQ at Strength 1.6 changes sharp images less than the original (detail 20.5 vs 25.2).

| LPIPS / detail | blur | upscale | noise | alias |
|---|---|---|---|---|
| P7 HQ 1.6 | 0.105 / 24.7 | 0.086 / 29.2 | 0.145 / 31.5 | 0.196 / 46.8 |
| Original | 0.110 / 26.9 | 0.088 / 30.2 | 0.156 / 32.7 | **0.178** / 46.8 |
| P7 Lite 1.6 | 0.114 / 27.7 | 0.095 / 30.7 | 0.157 / 32.9 | 0.179 / 47.0 |

P7 HQ dominates the original in sharp, blur, upscale and noise on both metrics. The remaining exception is HQ on aliasing (LPIPS); Lite matches the original there. Hence the existing guidance: Lite for heavily aliased content.

### H8: HQ alias-family LPIPS gap (val, `_h8.py`, `claude_h8_val.json`)

| HQ variant | sharp detail | blur LPIPS / detail | upscale detail | noise detail | alias LPIPS / detail |
|---|---:|---|---:|---:|---|
| shipping (peak allowance 1.09) | 11.44 | 0.1263 / 24.24 | 27.56 | 30.86 | 0.2010 / 42.82 |
| peak allowance 0 | 10.16 | 0.1320 / 25.04 | 27.84 | 31.11 | 0.1962 / 42.43 |
| peak allowance 0.55 | 11.10 | 0.1268 / 24.31 | 27.57 | 30.85 | 0.2010 / 42.81 |
| Lite | 14.01 | 0.1338 / 25.80 | 28.28 | 31.41 | 0.1921 / 42.93 |

**Findings.**
- The allowance explains about half of the gap to Lite (0.005 of 0.009 LPIPS).
- Removing it loses genuine thin-line and peak recovery on blur, upscale and noise (detail +0.8 / +0.3 / +0.25).
- HQ's alias **fidelity** already equals or beats Lite and the original (detail 42.82 vs 42.93 here; 46.8 vs 46.8 at equal strength). The gap is perceptual only.

**Kept** under the fidelity-first criterion. Guidance stays: Lite for heavily aliased content.

**Convergence.** Eight hypotheses were tested this round:
- H1, H2, H5 and H6 were rejected.
- H3 needed no change.
- H4 and H8 explained the remaining gaps as trade-offs.
- P7's colour fix was the only change that dominated.

Every remaining limitation traces to one of three causes:
- the unknown blur severity in a single frame (sharp vs soft, mild cases, near-Nyquist HF);
- the perception–distortion trade-off (original and CAS LPIPS at default strength);
- the pass/lookup cost of the noise floor (+0.037 ms at 4K).

### P7 held-out confirmation (test split, evaluation only)

- **Competitor dominance** (`_dom7.py` val search → minimal cover run once on test; `claude_test_cover_p7.json`, `claude_dominance_test_p7.json`). 28 of 29 competitor settings (CAS, RCAS, NIS, LumaSharpen, AdaptiveSharpen) are dominated on test in all five families' LPIPS. The exception, RCAS 1.5 + denoise (near-zero sharpening), is missed by Lite 0.4 only on sharp-image change, by 0.0004. The earlier paired CI for this pair included 0.
- **Original Acuity.** Not LPIPS-dominated: the alias family blocks it (Fast 1.5 vs original 1.0: +0.0078 alias only). On detail error, P7 HQ 1.2 beats the original in every family on val (`claude_h7_val.json`).
- **Motion, test** (`claude_test_motion_p7.json`, 11 scenarios, 60 FPS):
  - MC error: HQ spatial 17.03, temporal 16.45, Fast 16.55. P5 is 17.02 / 16.35; fixed P7 17.45 / 16.81. Competitors: LumaSharpen 18.21, RCAS 18.55, AMD CAS 18.97, NIS 19.50, original 19.13 / 17.69.
  - Flicker is best of all methods.
  - LPIPS: 0.043 vs original 0.041.
- **P7 vs P5 on the identical test protocol:**
  - P5 composite 0.683 vs P7 0.698. The difference is sharp-image change: P5 0.012 / 7.2 vs P7 0.017 / 11.0 (its strength cut, rejected by the user in-game).
  - Detail error: P7 ties on blur (23.72 vs 23.73) and is better on upscale (26.92 vs 27.28), alias (41.68 vs 42.61) and noise LPIPS (0.142 vs 0.148).
  - Mode 2 keeps P5 + the colour fix.
- **Not verified:** D3D12 timing. The harness times D3D11 only; the in-game ReShade statistics overlay is the way to check. In-game visual verdict pending.

### Original Acuity on the independent set; H9 (peak-softness gate); in-game D3D12 timing

**Equal-strength comparison on Kodak + Urban100** (`_h7i.py` → `claude_h7_indep.json`). Values are LPIPS / detail RMSE / out-of-range overshoot vs truth.

| Family | Original 1.0 | HQ 1.2 | HQ 1.6 |
|---|---|---|---|
| sharp | 0.0381 / 24.05 / 0.90 | 0.0177 / 16.42 / 1.80 | 0.0263 / 20.31 / 2.23 |
| blur | 0.1009 / 29.93 / 0.087 | 0.1095 / 28.72 / 0.103 | 0.0988 / 28.53 / 0.168 |
| upscale | 0.0742 / 35.26 / 1.16 | 0.0778 / 34.47 / 1.65 | 0.0767 / 35.68 / 2.18 |
| noise | 0.1431 / 33.67 / 3.03 | 0.1326 / 31.70 / 2.25 | 0.1322 / 32.73 / 2.50 |
| alias | 0.1060 / 50.61 / 0.60 | 0.0998 / 49.42 / 0.60 | 0.1072 / 51.72 / 1.07 |

- HQ 1.2 beats the original on LPIPS and detail for sharp, noise and alias (unlike val, alias LPIPS favours HQ here).
- HQ 1.6 beats it on blur.
- Upscale: the original keeps the LPIPS lead (0.0742). HQ 1.2 has lower detail error but higher LPIPS.
- **Regression found:** HQ overshoots the truth's 3×3 range more than the original on sharp, blur and upscale at comparable LPIPS (sharp 1.80 vs 0.90; HQ 0.8: 1.28).
  - The H8 ablation attributes this to the soft-peak allowance (val sharp out-of-range 1.40 → 0.15 without it).
  - Acuity's chroma error is 0.003 vs the original's 1.50 (sharp).

**H9: gate the peak allowance by peak softness** (`_h9.py`, `_h9b.py`, train only).
- The cue is ρ = |x2+y2| / (|x1|+|y1|) from the existing taps: a resolved 1-px peak gives 0.25, a smooth (blurred) peak gives 1, bilinear 2× gives 0.5. The allowance is multiplied by clamp((ρ−ρ0)/τ).
- It halves sharp overshoot (1.27 → 0.64 at ρ0 0.4).
- Matched against a uniformly scaled allowance at equal blur cost, it is no better:
  - soft(0.3, 0.2) vs peaks ×0.5: sharp 0.0174/10.06/1.02 vs 0.0176/10.12/1.08; upscale 0.0815 vs 0.0814;
  - soft(0.35, 0.3) vs ×0.25: 0.0164/9.72/0.79 vs 0.0163/9.71/0.78; upscale out-of-range 0.34 vs 0.29.
- **Rejected:** ρ does not separate resolved from unresolved peaks in natural images beyond what the allowance level already trades.
- Peak overshoot on sharp input therefore sits on the same blind sharp-vs-soft frontier as strength. The allowance level (1.09, fitted on the composite) is a trade-off, not a discrimination failure.
- Toggle `candidate_ref.PEAK_SOFT`, default None.

**In-game D3D12 (user-measured).** Dawnwalker, 2560×1440, HQ mode 1:
- Blocks 0.016, Cells 0.005, Restore 0.110 ms;
- technique total 0.170 ms GPU.

A noise-floor cost ablation (`_cost.py`) ran while the game was running and its times were about 2.2× inflated, so it is discarded (`_invalid_cost_noisefloor_game_running.json`). It needs a rerun with the game closed. The in-game per-pass numbers already show the stats passes cost 0.021 ms of 0.131 at 1440p.

### H10: is the original's advantage reachable? (indep, analysis only; `_h10.py` → `claude_h10_indep.json`)

Grid: HQ strength {0.8…2.5} × peak allowance {×1, ×0} × extra contrast allowance {0, 0.025}, checked for three-way dominance (LPIPS, detail, out-of-range) over Original 1.0 per family.
- **Sharp:** dominated by every peak-off HQ setting (out-of-range 0.22–0.36 vs 0.90).
- **Noise and alias:** dominated by many settings.
- **Upscale:** s1.6, no peaks, margin 0.025 gives 0.0745 / 34.97 / 1.08 vs the original's 0.0742 / 35.26 / 1.16. LPIPS is within 0.0003; detail and overshoot are better.
- **Blur:** s1.8 with no peaks interpolates to a three-way tie.
- **Conclusion:** the original's remaining edges are operating points. HQ's overshoot comes from the soft-peak allowance, which buys blur detail (28.5 vs ~30 RMSE) at the cost of overshoot on already-sharp peaks.

### H11 → P8: gate the soft-peak allowance by regional softness

The allowance is multiplied by clamp((m − m0)/τ), where m is mode 2's regional multiplier (0.5 sharp … 2 soft); Strength is unchanged.
- **Train** (`_h11.py`, `claude_h11_train.json`): at equal blur cost it beats uniform allowance scaling (H9b).
  - (0.5, 0.5) vs ×0.5: sharp 0.0157 / 9.48 / 0.44 vs 0.0176 / 10.12 / 1.08; upscale equal.
  - Noise LPIPS is 0.0016 worse (detail equal, overshoot lower).
- **Selected on val:** (0.5, 0.5), i.e. saturate(2m − 1). Smallest blur and noise cost of the grid.

| (LPIPS / detail / out-of-range) | P7 HQ | P8 HQ |
|---|---|---|
| val sharp | 0.0203 / 11.44 / 1.40 | 0.0172 / 10.44 / 0.53 |
| val blur | 0.1263 / 24.24 / 0.06 | 0.1270 / 24.39 / 0.04 |
| val upscale | 0.1001 / 27.56 / 0.34 | 0.1004 / 27.57 / 0.33 |
| val noise | 0.1606 / 30.86 / 1.68 | 0.1631 / 30.86 / 1.63 |
| val alias | 0.2010 / 42.82 / 1.77 | unchanged |
| indep sharp | 0.0096 / 11.85 / 1.28 | 0.0079 / 10.78 / 0.37 |
| indep blur / upscale / noise / alias LPIPS | 0.1265 / 0.0851 / 0.1376 / 0.0944 | 0.1269 / 0.0852 / 0.1387 / 0.0950 |

Fast with the same gate on val: sharp 0.0205 → 0.0189, out-of-range 1.20 → 0.70.

**Shader (P8):**
- `_ACUITY_REGIONAL` is now on for HQ/Fast in mode 1 (three passes); Lite keeps two.
- `AcuityRegional` returns the gate; only mode 2 scales Strength.
- Pipeline:
  - parity 168 + 5 + mode 2 + fixed;
  - negative control: the mirror without the gate fails at 0.039;
  - compile 3828 rows, 0 errors;
  - 1276 D3DCompile entries, 0 warnings.

**Side effects:**
- **Blurred-grating probe at 0.26 cycles/px (horizontal):** HQ recovery 0.54 → 0.437 of truth, about the blurred input (0.444).
  - The grating reads as sharp (m = 0.5), so the gate closes.
  - Natural images show this only weakly: val blur texture −4.27 → −4.33 dB, high band 0.585 → 0.588.
- **No change:** edges, ringing and halos.
- **Noise gain:** 1.033 → 1.031.
- **Motion (val):** MC 12.83 → 12.77, temporal 12.28 → 12.23, flicker 15.03 → 14.97; LPIPS 0.0455 → 0.0458.
- **CGVQD:** XeSS 0.0670 → 0.0668, ALSARR 0.1401 → 0.1400, NPPD 0.1610.
- **Why accepted:** a large fidelity gain on already-sharp content (the user's main use, game output) against a small HF-texture loss in blurred content. That loss is the known single-frame ambiguity between fine texture and sharp or aliased detail (H3, H6).

**P8 BSDS test** (third use of the split, frozen SHA in `claude_test_p8_frozen_sha.txt`, no tuning afterwards; `claude_test_p8_summary.json`). LPIPS / detail, P7 → P8:

| Tier | Composite | Sharp | Blur | Upscale | Noise | Alias |
|---|---|---|---|---|---|---|
| HQ | 0.6977 → 0.6950 | 0.0170 → 0.0142 / 10.98 → 9.98 | 0.1086 → 0.1092 / 23.72 → 23.90 | 0.0857 → 0.0860 / 26.92 → 26.94 | 0.1423 → 0.1446 / 29.84 → 29.88 | unchanged |
| Fast | 0.7045 → 0.7031 | 0.0174 → 0.0160 / 11.41 → 10.89 | | | | |

Lite and fixed modes are bit-identical.

### H12: is the grating regression fundamental? (`_h12.py` → `claude_h12_grating.json`)

A Gaussian blur maps a sinusoid to the same sinusoid at lower amplitude, so the blurred probe grating equals a *sharp* grating of the blurred contrast. Built directly, the two inputs differ by at most 2 code values at 0.26 cycles/px (max input difference: 1, 0, 1, 2, 3, 5 code values for 0.05, 0.10, 0.18, 0.26, 0.36, 0.46). On those inputs, HQ amplitude:

| Version | Blurred grating vs its truth | Sharp low-contrast grating vs itself |
|---|---|---|
| P7, at 0.26 | 0.54 | 1.218 (22% overshoot) |
| P8, at 0.26 | 0.437 | 1.000 |
| Both, at 0.18 | 0.773 | 1.181 |

- No blind single-frame method can restore the first without overshooting the second. The P8 "regression" is the same decision as its overshoot reduction, seen on the other input.
- The original's upscale-LPIPS lead is likewise a perception–distortion trade-off. It comes with detail error above the unprocessed input (indep 35.26 vs 34.47), and HQ reaches within 0.0003 LPIPS of it at lower detail error and overshoot (H10).

## Phase 9 (Claude): restoration intensity on real renders (P9)

Trigger: in-game the user needed Strength 4 to see P8. Goal: clearly perceptible, natural sharpening at normal settings, judged at matched intensity, real-game fidelity first.

**Audit (dev only).**
- XeSS audit reproduced exactly: P8 HQ LPIPS 0.06837 → 0.06680, PSNR 34.289 → 33.202, detail 14.020 → 16.540; 12/12 clips lose PSNR.
- Gain budget (`_p9_budget.py`): Nyquist protection keeps 0.29–0.35 of the raw correction, confidence 0.3–0.8, support ≈ 0.95, limiter 0.30–0.98. About 21% of the raw correction reaches XeSS frames; texture gets ~27% of edge gain.
- Spectral oracle (`_p9_spectral.py`, alignment ≤ 0.05 px except Park/2.3, Park/3, Street/3): reference/input amplitude 1.2–1.3 at 0.2–0.36 c/px, coherence 0.45–0.72 there and 0.1–0.4 above. The Wiener gain is ≤ 1 on average and up to 1.10 at 0.16–0.32 for Street/Park; Mushroom/1.5 is over-sharp. P8's transfer peaks at 1.4–1.5 near Nyquist.
- Matched-intensity metric: g_mid = √(P_out/P_in) in 0.10–0.30 c/px; g_hf (0.40–0.50) as the noise/alias proxy. P8 saturates at g_mid 1.263 at Strength 4 with g_hf 2.78.

**Hypotheses (dev + BSDS val; `_p9_pareto.py`, `p9_proto.py`).**
- H13 band term, Y − blur, strict 3×3 range limit, P8 noise-floor support. Shader form B9 (5×5 separable, q = 0.2). XeSS at g ≈ 1.10: B9 detail 15.08 / LPIPS 0.0646 / oor 1.38 vs P8 S0.8 16.80 / 0.0668 / 1.64; at g ≈ 1.24 B9 18.11 / 0.0687 vs P8 S4 26.59 / 0.117. BSDS sharp: far better than P8. **BSDS Gaussian blur and upscale: P8 better** (blur at g ≈ 1.25: LPIPS 0.096 vs ≈ 0.12).
- H14 additive hybrid (P8 + band): intermediate. Rejected.
- H15 switch by the existing softness gate w = saturate(2m − 1): P8 on soft regions (blur/upscale/alias BSDS match P8), band on sharp-reading regions (real upscaler output). **Selected.** Pixel-term leakage makes it slightly worse than pure B9 on val (k1.25: 23.31 / 0.0780 vs 22.62 / 0.0761).
- Later-opening switch (m0 0.75 / 1.0): more XeSS intensity, but loses P8's blur/upscale/alias behaviour (BSDS blur LPIPS 0.1172–0.1199 vs 0.1157). Rejected.
- Noise threshold: probes showed flat-noise gain 1.128 with the band at 1·nf. 3·nf gives 1.033 (P8 1.031), XeSS g 1.193 → 1.182, BSDS noise detail 27.40 → 26.86. **Selected (nfm = 3).** `grain` variants were identical (Grain protection defaults to 0).
- Gain K = 1.875 (default S = 0.8 → band gain 1.5); K = 2.5 added overshoot for little intensity.
- Fast with the same term behaves like HQ (dev XeSS S0.8: g 1.164, 17.04 / 0.0656).

**Checks before freezing.** Probes: edges/halo/ringing identical to P8; grating 0.26 c/px 0.437 → 0.463. Motion (val, mirrors): MC 12.88 vs 12.82 at default; S1.6 14.62 vs P8 S2.4 16.38. Val at g ≈ 1.21: P9 24.25 / 0.0814 / oor 4.59, better than P8 S2.4 (31.74 / 0.1209 / 5.67) and every competitor on LPIPS and overshoot (USM σ1 a0.5 23.87 / 0.0842 / 5.67).

**Implementation (P9, `532d6059…`).** See METHOD.md "Band term (P9)". A first version with 12 point taps cost +0.051 (HQ) / +0.071 (Fast) ms at 4K; 4 bilinear quadrant fetches cut this to +0.037 / +0.043. Pipeline: parity passes (negative control fails at 0.081), compile 3828/0, warnings 0.

**Test (run once, `claude_p9_test.json`).** At matched g, P9 beats P8 by a wide margin on XeSS Bridge, FRUC and path-traced spp, and beats CAS, RCAS, NIS, LumaSharpen, AdaptiveSharpen and the original everywhere. Plain USM σ1 is slightly better on LPIPS/detail on XeSS (0.0390 vs 0.0406) and FRUC (0.0431 vs 0.0505) with more overshoot (oor 2.66–2.86 vs 1.98–2.06). On path-traced noise P9 is best by far (LPIPS 0.165 vs ≥ 0.18 for all others at higher g). All sharpeners worsen LPIPS vs the near-native inputs.

**Limits.** Already-sharp photos are now sharpened (intended). BSDS upscale LPIPS +0.003 at default. Lite and mode 0 are unchanged (no softness map). Mode 2 and the temporal path are validated by parity only. The BSDS test split is spent; a fresh natural-photo test set needs a download.

**Independent check after the test (Kodak/Urban100, `indep_data.py`, `claude_p9_indep.json`).** At matched g, P9 is best on sharp (LPIPS 0.0187 vs ≥ 0.027 for every competitor, overshoot 0.58 vs ≥ 6.3) and equal to P8 on blur. On noise it has lower detail error and overshoot than P8 at matched g, but slightly worse LPIPS (0.1364 vs 0.1341); every competitor is far worse there. It loses on three families. On TAA8 (synthetic 8-tap jitter blur) it scores 0.0286 vs CAS 0.0184, LumaSharpen 0.0181 and P8 S1.6 0.0221. On upscale it scores 0.0893 vs P8 0.0852. On alias it scores 0.0967 vs about 0.085 for CAS/RCAS/USM, as P8 did. TAA8 contradicts the real XeSS/FRUC result: there, mild blur reads as sharp and the switch drops the better pixel-scale term. Real temporal-upscaler output is the priority, so P9 stays, but the switch is now the main open question (STATUS next steps).

**H18, keep part of the pixel term where the region reads sharp (rejected; `claude_p9_h18_dev.json`, `claude_p9_h18_bsds.json`).** u = (1 − w)(band + β·pixel) + w·pixel. On BSDS TAA, β = 0.5 improves LPIPS from 0.0268 to 0.0242 at g 1.183 (P8 S0.8: 0.0201 at g 1.129; CAS 0.5: 0.0224 at g 1.197). On real XeSS (dev), LPIPS worsens from 0.0658 to 0.0676 for +0.009 g, and the high-band gain rises from 1.53 to 1.62. Upscale and alias barely change. The pixel term helps synthetic jitter blur and hurts real upscaler output, so a fixed blend cannot serve both.

**H16, a looser band limiter (rejected; `claude_p9_h16_{dev,val,bsds}.json`).** Adding (1 − w)·margin·span, or taking the 5×5 range on the band share, raises g (dev S0.8: 1.182 → 1.204–1.246) but not quality at matched g. On dev, margin 0.25 gives LPIPS 0.0741 at g 1.227 vs P9's interpolated 0.071. On val it is slightly better (0.0921 vs 0.095) with more overshoot (6.40 vs 5.7). The strict 3×3 range is not the source of the gap to USM. Strength response (W10, val): g 1.14 / 1.22 / 1.28 / 1.31 / 1.36 / 1.40 at S 0.4–4; the limiter saturates the upper half of the slider.

**W1 probe (`_p9_w1.py`, `claude_p9_w1.json`, `claude_p9_w1_dev.json`).** In P9, Fine-pattern protection does not touch the band term: flat-noise gain stays at 1.033 and a sharp 0.26 c/px grating at 1.071 for protection 0–1 (P8: 1.10 → 1.00 and 1.045 → 1.007).

**H19 → P10: give the band term the pixel term's protection.** Band gain a·(1 − ρ·Stability·Nyquist), with the existing Nyquist cue |near| / (span·freq). Dev/val sweep over ρ ∈ {0.5, 1, 1.25}, K ∈ {1.875 … 4.5} (`claude_p9_h19*_{dev,val}.json`). ρ = 1, K = 4 matches P9's default intensity and is better on every metric at matched g on both sets (dev 0.0652 vs 0.0658; val 0.0784 vs 0.0814), with lower high-band gain (1.46 vs 1.53). Probes (`claude_p9_h19_probes.json`): noise gain 1.070 / 1.020 / 1.004 at protection 0 / 0.73 / 1; sharp-grating overshoot at protection 1 is 1.029 (P9 1.071); edges unchanged. BSDS val: sharp better; TAA worse (0.0299 vs 0.0268); others within 0.001. With ρ = 1 the band gain is exactly the pixel term's protection factor: one extra multiply in the shader, no timing change. Shipped as P10 (`0c0ae012…`). The test split was run once for P10 (`claude_p10_test.json`): better than P9 on XeSS, spp and FRUC. Indep (`claude_p10_indep.json`): sharp better, TAA8 worse, the rest equal.

**H17 → P11: band term in Lite (`p9_proto.lite9`; `claude_p10_h17_{dev,val,bsds}.json`, `claude_p11_h17c_{dev,val,bsds_val}.json`).** Lite in mode 1 had no softness map, so it needed the Scale pass. Variants: gated by w (H17g, needs the third pass) or band only (H17n), K ∈ {3, 4}. H17n loses P10 Lite's behaviour on soft families (BSDS blur LPIPS 0.150 vs 0.134), so it was rejected. H17g K4 at default, vs P10 Lite: dev XeSS g 1.133 / 16.41 / 0.0654 vs 1.092 / 16.78 / 0.0672; val 1.145 / 22.51 / 0.0743 vs 1.094 / 23.40 / 0.0771 (P10 Lite needs S2.0 for g 1.17, at LPIPS 0.109). K4 beats K3 at matched g on dev and val. The soft BSDS families equal P10 Lite; TAA is worse (0.0360 vs 0.0269, W3). Cost: 0.098 → 0.170 ms at 4K. H17c, a 4-fetch kernel (centre 0.216, cross 0.12, bilinear quadrants 0.019 each, 0.143 ms), had about the same LPIPS but 1–2% worse detail RMSE on every real-render family (dev 16.58 vs 16.41, val 22.95 vs 22.51, spp 25.55 vs 25.36), so the separable kernel shipped. Shader P11 `5d5b799b…`: `_ACUITY_REGIONAL` = ADAPTIVE ≥ 1, the two-pass Lite variant was removed. Parity 188/188, compile 3924/0, 1308 entries with 0 warnings. Test (run once for Lite, third use of the split): better than P10 Lite on XeSS, spp and FRUC (RESULTS_CLAUDE.md). Probes: flat-noise gain 1.008 (P10 Lite 1.043).

**W7: P10 through the GPU motion benchmark (`claude_val_motion_p10.json`, `_mode2.json`).** Val, 11 sequences at 60 FPS: MC error default 12.73 and temporal 12.20, vs P8 12.77 and 12.23; mode 2 12.87 and 12.24. No temporal regression from the band term on these synthetic sequences.

**H20: is the USM advantage on the XeSS/FRUC test clips (W4) caused by chroma sharpening? (`claude_p11_h20_{dev,val}.json`).** USM σ1 applied to luma only (additive, RGB-cube clamp) scores like RGB USM (dev XeSS a0.25: g 1.091, LPIPS 0.0635 vs 0.0633), so chroma is not the cause. A hard 3×3 range clamp on luma USM lowers g at equal a with similar LPIPS at matched g. On dev and val the P11 HQ default is better than luma USM at matched g (dev g 1.18: 0.0652 vs 0.0662; val g 1.20: 0.0784 vs 0.0833); USM is ahead on dev only at g ≈ 1.28 (0.0753 vs 0.0766). The test-clip gap (XeSS Bridge, FRUC) is therefore not reproduced on the selection data; separating a content-specific effect from a systematic one needs fresh real-render clips.

**Fresh real-render split (`p9_data.py` `fresh`, `claude_p11_fresh.json`).** With no download permitted, the 14 CGVQD clips that no phase had evaluated (NPPD 8 spp ×2, ALSARR ×4, Gaussian splatting ×8) were frozen as a new split and run once on P11. On NPPD and ALSARR, P11 at default reaches mid-band gains P8 cannot reach at Strength 4, with the lowest detail error of any sharpener at similar g. On Gaussian splatting the regions read as soft, P11 = P8, and USM/LumaSharpen/CAS are better at matched g (LPIPS 0.096 vs 0.108): the pixel-scale term's near-Nyquist gain (high-band 2.19) is wrong for this content (W15). Together with W3, this shows that the softness gate's choice between the pixel and band responses is content-dependent in both directions.

**In-game install (2026-12-01, user OK).** P11 (`5d5b799b…`) copied to Dawnwalker's `reshade-shaders\Shaders\Acuity.fx`. The file it replaced (SHA `b170061e…`, an unreleased P9 development build with band gain 1.875) is in `E:\sharpening\installed_backups\`. The user's preset is HQ with `ACUITY_TEMPORAL=1` and Preset 4 (Strength 1.45 fixed; the Strength slider applies only with Preset = Custom). The folder carries a RenoDXCommander "managed" marker, which may overwrite it.

### P11 in-game capture (`_p11_ingame.py` → `claude_p11_ingame.json`)

P11 installed in Dawnwalker with the user's OK. ReShade `SaveBeforeShot` gave 13 exact pairs (one black, skipped); captured PNGs and a 2× crop sheet are in `ingame/p11/` (only the crop sheet is tracked). Gains per setting are in RESULTS_CLAUDE. Visible at S1.45–1.63, subtle at S0.8 on dark cutscenes, edge outlines at S4. Settings and `ReShade.ini` were restored from `E:\sharpening\installed_backups\` afterwards.

**In-game frames offline and H21 (pooled limiter, rejected).** The SDR mirror reproduces the in-game change from the Before PNGs (correlation 0.98–0.99 at S1.63/S4; `claude_p11_ingame_repro.json`). The gate reads 76–93% of most game frames as sharp, so the band term acts in-game (`claude_p11_ingame_gate.json`). At S4, 67–78% of active pixels sit near the 3×3 range limit. H21 shares the limiter attenuation over a neighbourhood (max or RMS, 3×3/5×5): locally linear, but it loses most of the gain and is no better at matched g (val XeSS g 1.20: LPIPS 0.0791–0.0837 vs ship 0.0784; dev 0.0681–0.0701 vs 0.0670; `claude_p11_h21_{dev,val}.json`). Per-pixel clipping is not the fidelity limit; S4's crunchy look is its intensity (g ≈ 1.4).

**H22, later-opening or no softness switch in HQ (rejected; `claude_p11_h22_{dev,val,bsds_val}.json`).** Re-run of P9's later-opening test under P10/P11 (K = 4, shared protection). Band everywhere at matched g 1.20 is equal or better on real renders (val XeSS LPIPS 0.0770 vs 0.0779, detail 22.01 vs 23.27, high-band gain 1.23 vs 1.39) but much worse on BSDS blur (0.1505 vs 0.1200), TAA (0.0457 vs 0.0326), upscale (0.1242 vs 0.0861) and alias (0.1977 vs 0.1703). m0 = 0.75 is the compromise (blur 0.1279, upscale 0.0971, TAA 0.0383, same real gain). The switch's trade-off is confirmed; W3/W15 need a cue that tells real soft renders from synthetic blur, not a different threshold.

**W2 probes (`_p11_w2probes.py`, `claude_p11_w2probes.json`).** Synthetic HUD (Arial 11–24 px, UI lines) over flat and textured backgrounds reads sharp, so the band term acts. Near glyphs P11 HQ changes pixels about twice as much as P8 at the same Strength (S0.8 RMS 11.2 vs 5.0 codes, max 65 vs 26; USM σ1 a0.5 16.3 / 47), always inside the 3×3 range: text gets crisper, without halos. Flat backgrounds are untouched. Aliased (point-sampled) and anti-aliased gratings at 0.30–0.45 c/px get identical gains from every method; P11 (1.04 at S0.8) amplifies them like P8 and far less than USM (1.23).

**Gameplay frames (`_p11_gameplay.py`, `claude_p11_gameplay.json`).** With the user's go-ahead, the save was loaded and two gameplay frames with HUD captured (in-game S4). Mirror vs game: corr 0.994–0.995. Offline sweep: P11 at S0.8 gives scene mid-band gain 1.13–1.19 against 1.07–1.08 for P8 at Strength 4, with high-band gain 1.20–1.23 vs 1.78–1.81; HUD change 4.9–5.0 vs 7.8–8.2 codes RMS. The 2× crops show crisper roof tiles and foliage for P11 S0.8 and jaggy, dotted edges for P8 S4. A standing-still burst for foliage shimmer failed because F9 is also the game's quick-load.

**User verdict (2026-12-01).** Playing Dawnwalker at Preset 4: "the sharpening is clearly visible and no foliage shimmer in motion." The user also approved downloading new real-render data with native references.

**FH6, fresh real-render test (`fh6_data.py`, `claude_p11_fh6_{dev,test}.json`).** FSR 4.1.1 vs native TAA from Forza Horizon 6 (Hugging Face, CC BY-NC 4.0, user-approved download). Reference aligned by phase correlation; frames rejected by a shift/low-pass rule fixed from the pairs alone; dev Clips 01–03, test Clips 05/06/08, test run once on frozen P11. The reference has 9–22% more mid-band and 28–36% more high-band amplitude than the FSR input, so restoration is warranted. Test: P11 HQ S0.8 g 1.214, LPIPS 0.1451 (input 0.1457), detail 15.34; P8 at Strength 4 reaches only g 1.212 at LPIPS 0.1919, detail 20.75. At matched g P11 beats USM, CAS, RCAS, NIS, LumaSharpen and AdaptiveSharpen on LPIPS, detail error, high-band gain and overshoot. W4's USM advantage does not reproduce here.

**H22 on FH6 dev (`claude_p11_h22_fh6_dev.json`).** Band everywhere at g 1.20: LPIPS 0.1444, detail 15.47 vs ship 0.1449 / 15.68. Three real-render sources now agree that the switch costs ≤ 0.001 LPIPS on temporal-upscaler output, against 0.03–0.04 saved on blurred and spatially upscaled content. W3/W15 are recorded as a measured trade-off.

**DLSS vs native and 1440p (`dlss_data.py`, `claude_p11_dlss_test.json`, `claude_p11_ingame_1440p.json`).** The user captured 6 Dawnwalker scenes at 2560×1440, each with DLSS Balanced and DLAA (SaveBeforeShot, frame generation off). DLAA carries only 0–6% more mid-band amplitude than DLSS Balanced, so sharpening cannot get closer to native here; at matched intensity P11 is far ahead of P8 (g 1.10: LPIPS 0.0628 vs 0.0857; P8 tops out at g 1.12) and ahead of every competitor on LPIPS, high-band gain and overshoot; USM σ1 has slightly lower detail RMSE at g ≥ 1.15 (W4). In-game at 1440p the user's preset gives mid-band gain 1.27–1.29.

**H23, Gaussian band kernel (rejected; `claude_p11_h23_{dev,val,fh6_dev}.json`).** A 5×5 Gaussian high-pass (σ 0.8–1.2) in place of the band kernel is worse at matched g on all three selection sets (g 1.20: dev 0.0681–0.0738 vs 0.0670, val 0.0795–0.0882 vs 0.0779, FH6 dev 0.1464–0.1516 vs 0.1449), worst at small σ. The shipping kernel's reduced near-Nyquist gain is confirmed; USM's lower detail RMSE on some sets is not a kernel-shape effect.

## Phase 10 (Claude): tool-driven optimization (P12) and weakness work

Tools (TOOLS.md): RTI fxstat/reshadefx_cli_fixed/reshadefx_rga built with MSVC (`build_rti.bat`), AMD RGA 2.15, SweetOpt `sopt-fx`, the reshadefx-optimization skill. Baselines: `claude_rti_baseline_p11.json`, `claude_fxstat_p11_hq.json`.

- **Performance mode** (CeeJay's question) changes Acuity by about 5 VALU: the vertex shader already resolves the settings once per draw.
- **O1 → P12, kept:** drop `saturate` on UNORM back-buffer reads, debug view behind a uniform branch. HQ main COST 456 → 397; bit-exact on GPU (`claude_equiv_o1.json`); 4K HQ/Fast default −8%, fixed −6/−9%, Lite fixed −6 to −12% (`claude_timing_variants_o1*.json`).
- **O2, rejected:** `tex2Dlod` with offsets instead of `tex2Dfetch`: fewer DXBC instructions, +28 to +35% time on HQ.
- **O3, rejected:** `[flatten]` on Lite's band branch: +2 to +3% Lite default.
- **SweetOpt:** its only general gain was the saturate removal. Rewrites valid only on narrowed input ranges (scRGB) were rejected; HDR micro-rewrites measured equal on RDNA, skipped.
- **W17 / Lite adaptive cost** (`claude_timing_breakdown_o1.json`): 4K Lite 0.058 fixed + 0.032 statistics passes + 0.079 regional read and band term. Stats passes are ~0.03 ms in every tier; the band's 8 fetches are the kernel minimum.
- **W16 / HUD** (`_w1_hud.py`, `claude_w1_hud_dev.json`): at matched scene g, P11's HUD change is mid-pack (HQ 10.97 at g 1.15; USM 10.60, NIS 11.59, CAS 9.50, RCAS 4.51). **H24** (contrast-damped band gain) halves it but loses at matched g on XeSS dev (overshoot), Lite and FH6 dev (`claude_p12_h24_*.json`): rejected.
- **W9 / temporal on real footage** (`_w2_temporal.py fh6_dev`, `claude_p12_w2_temporal_fh6_dev.json`): at matched g ≈ 1.21 HQ has the lowest high-frequency frame-difference amplification (1.37; USM 1.43, AdaptiveSharpen 1.51, LumaSharpen 1.75, P8 S4 2.16); relative correction flicker is mid-pack (1.21 vs USM 1.18). The temporal history barely changes it (1.359). Mirror labels say P11; output is identical to P12.
- **H25 / W17, 4-fetch Lite band kernel, rejected:** pinwheel fit to the band response; Lite default −15% time (4K 0.168 → 0.142 ms), but at matched g it loses on all sharp-reading sets (val XeSS g 1.15: 0.0777 vs 0.0753; BSDS sharp 0.0314 vs 0.0283) with more high-band gain. No 4-fetch pinwheel keeps the 8-fetch mid/high balance (`claude_p12_h25_*.json`, `claude_timing_variants_h25.json`).
- **W15 / Gaussian splats** (`_w15_cue.py`, `claude_p12_w15_splat_dev.json`): every sharpener worsens LPIPS vs the input on the Clothes splats; the references are as smooth as the inputs (high/mid ratio 0.0071 vs 0.0066), while BSDS blur loses most of its high band (0.019 vs 0.14). Splat inputs look like heavy blur to any single-frame cue, so this is an information limit, not a gate threshold. USM σ1 is least bad at matched g through lower high-band gain.
- **P14:** debug views 3–5 (softness gate, noise floor, limiter attenuation), bit-exact elsewhere, zero cost. The `\0` hazard recurred in a scripted edit of `ui_items` (caught by an assert before writing); the line was edited with the Edit tool. W9 temporal result confirmed once on FH6 test (`claude_p13_w2_temporal_fh6_test.json`).
- **W16 / HUD cue** (`_w16_cue.py`): plateau cue (≥ k 3×3 texels at the window max/min on high-contrast windows) TP 0.35 at scene FP 0.08 (k 4); no usable single-frame separation. Recorded as a limit; README points to mask-based HUD protection.
- **P15:** H25 offered as opt-in `ACUITY_LITE_FAST_BAND=1` (Lite default −14 to −16%, documented quality cost); default build bit-exact vs P12 after keeping the original inline band expression (a temporary variable had reordered float ops by 6e-8).

## Phase 11 (Claude, 2026-12-02): next-generation architectures (NG cycle), P15 retained

Full record, acceptance criteria and held-out tables: [NG_RESEARCH.md](NG_RESEARCH.md). Scripts: `ng_proto.py`, `ng_sets.py`, `_ng_*.py`. Mirror toggle `candidate_ref.BAND_HP` (default None).
- **NG-1 spectra** (`claude_ng_spectra.json`, figure `figures/ng_frequency_response.png`): on real renders the Wiener response is ≤ 1 everywhere and coherence falls to 0.07 at Nyquist. The reference's extra energy peaks at 0.25–0.35 c/px. **NG-E1 least squares** (`claude_ng_lsfit.json`): global and 72 hashed kernels blur or are neutral. Deconvolution is a limit (W20).
- **H26 band-pass** (`claude_ng_a1_*.json`): Equivalent (XeSS/FH6 gain, NPPD/soft-synthetic loss).
- **H27 directional** (`claude_ng_b1_*`, `_b2_*`): Specialized (FH6 robust, XeSS dev loss, held-out narrowly fails).
- **NG-E2 / NG1 LPIPS-trained kernel** (`_ng_learn.py`, `claude_ng_e2*_kernel.json`, `claude_ng_candidate_ng1.json`, `claude_ng_e3_*`, `claude_ng_fast_*`): strong at matched mid-band gain, but near-equal at matched gradient energy and worse on synthetic TAA. **Not promoted** (`claude_ng_verdict.json`).
- Checks: `claude_ng_probes.json`, `claude_ng_hud.json`, `claude_ng_temporal.json`. Competitors: `claude_ng_competitors.json`. Experimental shader: `bench/experimental/AcuityNG1.fx` (compile `claude_ng1_compile.json`).
- **W19:** compute/temporal paths +1–4% vs P11 at 4K (`claude_timing_cs_p15.json`, `claude_timing_cs_bisect.json`).
- **P16 (W19 fix, bit-exact):** `saturate` restored on the CS tile load (identity on UNORM, skipped for scRGB) plus a uniform-branch debug value. Bisect: `experimental/AcuityCSa.fx` (saturate only) and `AcuityCSb.fx` (branch only); both together −1.5 to −4.2% and −0.5 to −4.3% in two independent runs (`claude_timing_cs_w19.json`, `_rep.json`, script `_time_cs_w19.py`). GPU equivalence 51/51 cases at 0 codes (`claude_equiv_p16_vs_p15*.json`, `_equiv_gpu.py … compute`). RDNA3 ISA +3 VALU (NVIDIA-only gain).

## Phase 12 (Claude, 2026-12-02): P17 sharpening-quality research, P16 retained

Full record, pre-registered criteria and tables: [P17_RESEARCH.md](P17_RESEARCH.md). Scripts: `p17_sets.py`, `_p17_*.py`, `_p17c_parity.py`. Mirror toggles `candidate_ref.LIMIT_SP`, `LIMIT_R5` (default off).
- **SweetOpt on P16** (`ext/sopt-out-p16/`): 12/13 regions rejected (range assumptions or not bit-exact). S368 is bit-exact but not faster (`claude_equiv_s368*.json`, `claude_timing_s368.json`); parked in `experimental/AcuityS368.fx`.
- **O1 oracle / L1 / L2 allocation** (`_p17_oracle.py`, `_p17_predict.py`, `_p17_alloc.py`): the oracle is worth 2–6%, but it is not predictable from the input (R² < 0; the learned allocator is near-constant). This extends W20.
- **SL (5×5 limit range):** rejected (= H16). **SM/SP (Strength-scaled allowance):** LPIPS gain with 4–23% edge overshoot, rejected (`claude_p17_probes.json`). **SPg (peak-gated):** edges identical to P16; better thin lines (`claude_p17_lines.json`).
- **D1–D6 directional:** a noise gate does not fix B1n (D1). Tangent-smoothed band term: D2, D3 (`claude_p17_d*_*.json`). Best robust variant: r3 p2 (D6).
- **Selection on val** (`claude_p17_sel_val.json`, `_sel_dev`, `_sel_bsds_val`): D r3p2 + SPg frozen as **P17c**.
- **Regression suites, run once** (`claude_p17_final_*.json`, `_p17_verdict.py` → `claude_p17_verdict.json`):
  - criteria 1 and 3 pass;
  - criterion 2 fails (oor +8.0% at g_mid 1.25, from SPg);
  - criterion 4 mixed (worst-pixel HUD change +7–23%, from D; temporal, noise and edges equal or better).
  - **Equivalent / Inconclusive.** Post hoc, D alone passes 1–3 and becomes **P17d**, which awaits fresh captures.
  - Competitors: `_p17_comp.py` → `claude_p17_competitors.json`.
- **Shader** `experimental/AcuityP17c.fx`:
  - parity `claude_p17c_parity.json` and `_exact.json`;
  - compile `claude_p17c_compile.json`;
  - warnings `claude_p17c_warning_check.json` (also `claude_p17a_warning_check.json`);
  - timing `claude_timing_p17c.json`.
- **Harness:** `gpu/gpurun.cpp` optional full-res passes; `acuity_gpu.fullres_options`; `compile_matrix.py` and `warning_check.py` take a variant path.
- **D7** (after the regression run, dev/val only): cap the tangent-smoothed band term at 1.25× the own band term (`claude_p17_d7_*.json`, `claude_p17d_cap_parity.json`). Keeps ~70–80% of D's gain; worst-pixel HUD change within +1–3% of P16. Shader define `ACUITY_TANGENT_CAP=125`.
- **D8** (Tier 1 screening, dev/val only): tangent smoothing of the pixel-scale detail term too (`claude_p17_d8{,b}_*.json`). Gains on BSDS sharp (−9 to −20%), splats and real renders; losses on synthetic blur/upscale (+0.3 to +12%) that shrink with lower weight or higher coherence power. Details in P17_RESEARCH.md.
- **Test orchestration** (Acuity's own wrappers only; external tools unchanged): `_rti_baseline.py` caches RGA runs by the SHA-256 of the SPIR-V fxstat generates, plus tool versions, ASIC and flags, and runs in parallel with timeouts and resumable output. `compile_matrix.py` and `warning_check.py` run in parallel (65 s / 14 s; output identical to the serial run). The RGA keys confirmed `AcuityCSab.fx` ≡ P16 (comments only), so the 54-minute rerun was redundant; a cached P16 rerun takes 39 s and matches it exactly. Rules: "Validation tiers" in CLAUDE.md / AGENTS.md.
- **D9–D10** (dev/val only): D7 + D8 soft (pixel-scale term smoothed along the tangent, weight 0.2, coherence⁴) selected over D8 r2. D10 builds the tensor from 3×3 gradients in the main pass (no tensor pre-pass) at equal real-render quality. Shader builds P17e (D8) and P17f (D8 + D10) via opt-in defines in `AcuityP17c.fx`. P17f: dev/val real renders −2.4 / −4.1% LPIPS vs P16 (g_mid 1.15 / 1.25), no artefact regression, synthetic blur/upscale +2–5%, HQ 4K +130%. Recommended for the fresh-data run. RGA parallelism measured: 4 runs 297 s serial, 157 s with 4 jobs.
- **P17f held-out check and P17g:** the pre-registered `splat_test` (Dock) check is consistent (−1.5 / −3.3% LPIPS vs P16). P17g packs the tangent frame into the single pre-pass (same algorithm): HQ 4K +112% vs P17f +131%.
- **P17f regression-suite run (pre-registered, once):** criteria 1–3 pass (real −2.76 / −5.31%, oor −0.1 / −6.0%), criterion 4 fails on HUD worst pixel only (+3–6%) → Equivalent / Inconclusive; P16 retained. Strongest candidate so far on every real-render suite.
- **D11** (dev only): band cap 1.0 and/or capped D8 term leave P17f's HUD worst pixel at matched g unchanged (±1%) and cost 0.1–0.6 points of real-render gain; rejected. The excess follows the higher Strength P17f needs for the same scene g.
- **SRGD fresh-data check (pre-registered, once; owner-approved download, 1.1 GiB, Apache-2.0):** UE renders, 540p bicubic 2× vs 1080p, 4 scenes. P17f vs P16: mean LPIPS +2.25 / +0.86% at g_mid 1.15 / 1.25, worst scene +5.5%; detail, g_hf and oor better. Not supported; P16 retained (`claude_p17f_srgd_{test,verdict}.json`).
- **S cycle / P17h (dev only):** the SRGD loss is entirely D8 (the band term is inactive on fully soft content). Fading D8 out by regional softness (m 1.2 → 1.6) gives P17h: identical to P17f on temporal-upscaler sets, SRGD +0.2% (P17f +2.3%), BSDS worst +1.8% (P17f +5.4%), splats keep −3.8 / −5.9%. HUD unchanged (W16). Parity and compile pass; cost equals P17g. Held-out SRGD check pre-registered, waiting for the owner's download approval.
- **P17h held-out SRGD check (pre-registered, once; owner-approved download, 1.57 GiB):** 4 unseen UE scenes, 540p bicubic 2× vs 1080p. P17h is within ±0.2% LPIPS of P16 in every scene (mean +0.09 / +0.07%); P17f is +2.6 / +2.5% on the same scenes. The fade generalizes. g_grad 1.25 is unreachable in ParticleEffects, so the script flags the run "incomplete". P16 retained; P17h is the candidate for fresh temporal-upscaler captures.
- **Owner brief (P17h):** no new public DLSS/FSR/XeSS-vs-native set exists (requirements in CAPTURE_GUIDE.md). W16 analysed: the HUD worst-pixel excess is isolated on glyph curves, and HUD rms, p99 and HUD-crop LPIPS are lower than P16's at matched scene g. Compute pre-pass `ACUITY_TANGENT_CS` (same output, max 0.016 codes): 4K HQ 0.591 → 0.562 ms (P16 0.278), 1440p −4%, 1080p unchanged. The remaining extra cost is mostly the full-resolution pre-pass itself (0.23 of 0.28 ms). P16 retained.
- **X1 rejected:** P17h with NG1's LPIPS-trained band kernel gains only on NG1's own training/selection data; BSDS val g_grad TAA +14% (P17h −2%).
- **Arm Bistro (NSS test sequence) downloaded with the owner's approval.** `arm_data.py` reads it and holds a textbook TAAU, but that TAAU's output reads soft (m 1.1–1.4 vs 0.5–1.1 for real upscalers), so the data is kept unused until NSS output is available.
- **X2 rejected** (P17h with band-term gain 1.15 / 1.3): HUD worst-pixel excess rises with the gain.
- **Arm NSS fresh-data run (pre-registered, once):** NSS v1.0.1 (ng-model-gym main `55b5b77d`, PyTorch backend, CPU; owner-approved) on Arm Bistro. P17h vs P16: +0.84 / −5.75% LPIPS at g_mid 1.15 / 1.25, +0.37 / −4.00% at g_grad; mean −2.13% but one target above +0.5% → not supported, P16 retained. Detail, g_hf and oor better everywhere; best-Strength LPIPS ties (0.0655). `claude_p17h_arm_nss{,_verdict}.json`.
- **Y1 (diagnosis on NSS, now dev):** D7 slightly negative, D8 carries the gain; the in-sample MSE-optimal linear/hashed oracle barely sharpens (g 1.056), makes LPIPS worse than the input and cuts detail RMSE by only 3.5%: little linear-recoverable detail remains, so the LPIPS headroom at moderate intensity is perceptual contrast. Nothing tuned on Bistro.
- **Z1 rejected:** P17h without D7 keeps only a fraction of the gain on XeSS/FH6 dev/val; D7 stays.
- **QRISP development cycle:** Y2 components (D8 causes the DLSS loss; D7 mixed across upscalers), QRISP oracle (the MSE-optimal correction blurs: upscaler output carries more mid-band energy than the reference), F1 band-q sweep (finer band wins at g 1.15, coarser at 1.25), F2 q rising with Strength (selected on QRISP + NSS, fails on XeSS val +1.8% and BSDS val +2.5%; rejected).
- **Y3 limiter variants (all 8 evidence sets):** SL and SP trade gains on some sets for losses on others; rejected. No re-allocation of P16's terms is better on the totality of evidence; P16 retained.
- **Y4/P17j (D7 faded by regional softness):** the leave-one-set-out cue test favoured m < ~0.9 at g 1.25, but the per-pixel version is about 0 on QRISP/NSS (the sets never used to select D7); not promoted.
- **E1 shock-filter edge restoration (new non-linear class):** worse than P16 at matched intensity everywhere unless capped back to the band term's magnitude, then about neutral; rejected (`claude_p17y_evidence_e1.json`).
- **M1 multi-frame fusion (optical flow from the input):** about −1.2% LPIPS on QRISP at high intensity only, from aliasing suppression (detail error unchanged); needs in-shader flow, not pursued. **B1 bilateral prefilter:** worse everywhere. **M2:** temporal history neutral on per-frame quality.
- **DZ1 depth-gated strength (Bistro):** opposite best direction on NSS vs TAAU output; rejected.
- **A1 matched-artifact read-out:** no candidate is stronger at P16's overshoot / noise-gain level; LPIPS gains there come from lower intensity.
- **L1 learned non-linear band term (cross-set folds):** held-out +2 to +17% worse at g_mid 1.25; rejected.
- **Cycle T/AB/IT (nine sets, pre-registered):** T1 transfer domain (γ 0.75 neutral, linear light worse), AB1 per-pixel band scale from a gradient-ratio blur estimate (wins only on sharp content), IT1 cascaded P16 (NSS −6 to −8%, QRISP/SRGD/splats +3 to +5%). All rejected (`claude_p17t_*`). IS1 per-frame P16/IT2 selector (high-band ratio or regional m, leave one set out): no gain (`claude_p17is_select.json`).
- **GameIR fresh-data run (pre-registered, once):** CARLA Town05 mini test SR shard (720p Lanczos-3 ×2 vs 1440p render), 2 families, 109 tiles. P17j a / D7 local −0.1 to −0.3%, SL r1.0 ±0.0% vs P16 at every target; threshold −1.0%. Not supported; P16 retained (`claude_p17g_{gi_gameir_test,evidence_gameir,artifact_gameir}.json`).
- **IT2e, O2–O4, cycle PS:** IT2e edge-gated cascade rejected; per-family oracle selection worth only −1.7 to −3.0%; P17s (D8 ramped with Strength) a/b/c fail the advance rule, P17h passes it (`claude_p17t_*it2e*`, `claude_p17o_*`, `claude_p17ps_*`).
- **Cycle PS fresh validation (pre-registered, once, 2026-12-03):** QRISP training scenes ScifiFacility / FloodedGrounds / CBApocalypse through the fixed TAAU (MV and jitter conventions measured from the inputs; 63 tiles) + GameIR mini train shard (4 towns). P17h vs P16 union means +0.87 / +0.40 / +0.46 / −0.26% (g_mid / g_grad 1.15 / 1.25), worst family +2.33%: **fails; P16 retained.** P17s c −0.2 to −0.5% (info only). `claude_p17fr_*`.
- **Cycle LL (robust, local-Laplacian-style band term; 11 sets, pre-registered):** per-tap tanh remap of the band high-pass's neighbour differences loses +1 to +4% on average (BSDS / val / FH6 up to +12%) and wins only on the aliased QRISP sets (−0.4 to −1.1%); the small-difference boost (LLb) is +0.2 to +0.5%. Rejected (`claude_p17ll_*`, `_p17_cycle_rule.py`).
- **Cycle CH (chroma detail term after P16; 11 sets, pre-registered):** −0.1 to −0.3% on average, artefact-neutral, mostly on spatial upscales (SRGD −1.8%). Rejected as too small (`claude_p17ch_*`).
- **Cycles CB / CB2 / CB3 (combinations; 11 sets):** D7 + ½ capped shock step + softness-faded, Strength-ramped D8 + softness-gated chroma (**CB j**) reaches −0.98 / −1.96 / −0.88 / −1.51%, worst set +0.34%, LOSO −1.81%; misses the g_mid 1.15 mean rule by 0.02. Frozen as the leading development candidate; not advanced (`claude_p17cb*_*`).
- **CB j fresh validation (pre-registered, once; 7 remaining QRISP training scenes):** −0.22 / +0.53 / −0.18 / +0.19% vs P16 (g_mid / g_grad 1.15 / 1.25); fails the strong-intensity rules; retired, P16 retained (`claude_p17cbv_*`).
- **QRISP fresh-data run (pre-registered, once):** 3 Unity test scenes, DLSS 2.2 and FSR 1.2 vs the 2160p-MSAA reference, 6 families, 101 tiles. P17h vs P16: +0.81 / +0.00% (g_mid 1.15 / 1.25), +0.35 / −0.13% (g_grad); worse on all DLSS families (up to +2.8%), better on FSR (−0.4 to −1.8%). Not supported; P17h retired, P16 retained. Detail RMSE and g_hf better at every target (`claude_p17h_qrisp{,_verdict}.json`).
