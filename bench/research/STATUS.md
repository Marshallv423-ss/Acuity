# Acuity: current status and handoff

Last updated 2026-12-01 (Claude, phase 9: P9 band term; matched-intensity real-render evaluation). Update this file whenever the shader, the baselines or the priorities change.

## Shipping shader state

- `E:\sharpening\Acuity.fx` SHA-256 **`532d605975790c2eb75292db7da66b2d35319cf94263e953c0ed0dabb4a9f0ec`**. **"P9"** = P8 + a band term in HQ/Fast regional modes (research log, phase 9; [METHOD.md](METHOD.md#band-term-p9)).
  - **Why:** on game upscaler output P8 kept only ~21% of its raw correction (the Nyquist protection and confidence attenuate everything near the pixel scale), so textures got ~27% of edge gain and its mid-band gain saturated at 1.26 even at Strength 4. Hence the user's Strength 4. The spectral oracle (XeSS vs native) shows the recoverable signal sits at 0.1–0.3 cycles/px, while P8's gain peaks near Nyquist where coherence with the reference is lowest.
  - **Algorithm:** amount = g · P8 amount + (1 − g) · 1.875 · Strength · support₃ · (Y − blur₅ₓ₅ Y), with g = the P8 softness gate saturate(2m − 1). The blur is separable [0.1, 0.1, 0.6, 0.1, 0.1]. support₃ uses 3× the regional noise floor. The P8 limiter (local range + gated peak allowance) applies to the blend. Soft regions (g = 1) are exactly P8. Lite, mode 0 and HDR handling otherwise unchanged.
  - **Cost:** the PS path reads the 16 off-axis texels as 4 bilinear quadrant fetches (exact for SDR/HDR10/HLG, whose luma is linear in code values; scRGB uses point taps). New sampler `AcuityBackBufferLinear` is declared after the stats textures (t4 in the harness). The CS path reads shared luma.
  - **Validation:**
    - parity 168 spatial + mode 2 + fixed + 5 temporal (SDR 7.0e-4, scRGB 0.0157, within the bilinear-m allowance; dominated by Strength 3 cases); negative control (mirror without the band) fails at 0.081.
    - compile 3828 rows, 0 errors; 1276 D3DCompile entries, 0 warnings.
    - `gpurun.exe` rebuilt (`2f9abf8f…`) to bind the backbuffer at t4 in 3-pass PS runs.
  - **Timing** ([claude_timing_p9_modes.json](claude_timing_p9_modes.json), median of 9, game closed; P8 timed in the same session):
    - 4K default: HQ 0.294 (P8 0.257), Fast 0.254 (P8 0.211); fixed and Lite unchanged (0.207 / 0.064 / Lite default 0.099).
    - 1080p default: HQ 0.077 (P8 0.067), Fast 0.067 (P8 0.057).
    - Cost depends on the fraction of sharp-reading regions (the band branch is skipped where g = 1). A first version with 12 point taps cost +0.051 / +0.071 ms at 4K.
  - **Real-render test, run once after freezing** (`p9_data.py` test: XeSS Bridge 6, path-traced spp 5, NVIDIA FRUC 8; [claude_p9_test.json](claude_p9_test.json)). g_mid = mid-band (0.1–0.3 c/px) gain, the matched-intensity axis:
    - XeSS: P9 HQ default g 1.153, detail 13.17, LPIPS 0.0406, oor 2.06 vs P8 s2.4 g 1.175, 18.04 / 0.0697 / 2.50. USM σ1 a0.5 g 1.180, 12.89 / 0.0390 / 2.66.
    - FRUC: P9 g 1.182, 13.60 / 0.0505 / 1.98 vs P8 s2.4 g 1.218, 20.93 / 0.1087 / 2.61. USM σ1 a0.5 g 1.194, 12.67 / 0.0431 / 2.86.
    - Path-traced (noisy): P9 g 1.103, 31.62 / 0.1653 / 11.53. P8 cannot exceed g 1.046 (Strength 4: 42.22 / 0.2454). Every competitor is far worse (CAS 0.5: 41.96 / 0.2437).
    - CAS, RCAS, NIS, LumaSharpen, AdaptiveSharpen and the original are worse than P9 at matched g in all three families. Plain USM σ1 is slightly better on LPIPS/detail on XeSS and FRUC but overshoots more.
    - Every sharpener worsens LPIPS vs the input on these sets (the inputs are already near native).
  - **Val (xess_synthetic Park/Street, selection; [claude_p9_pareto_val_ship.json](claude_p9_pareto_val_ship.json)):** P9 HQ default g 1.209: 24.25 / 0.0814 / 4.59; P8 s2.4 (g 1.208) 31.74 / 0.1209 / 5.67; USM σ1 a0.5 23.87 / 0.0842 / 5.67; CAS 0.5 27.06 / 0.1113 / 7.87.
  - **Probes** ([claude_p9_probes.json](claude_p9_probes.json), HQ default): edge width/overshoot/ringing/halo identical to P8; noise gain 1.033 (P8 1.031; 1.128 before the 3× noise threshold). Blurred grating 0.26 c/px 0.437 → 0.463.
  - **Motion** (val, 60 FPS, mirrors; [claude_p9_motion_val.json](claude_p9_motion_val.json)): MC error P9 default 12.88 vs P8 12.82; at higher intensity P9 S1.6 14.62 / LPIPS 0.034 vs P8 s2.4 16.38 / 0.039.
  - **Costs on BSDS val (synthetic):** already-sharp photos are now sharpened (g 1.166, detail 14.47 vs P8 10.14): intended, the user wants perceptible sharpening at normal settings. Upscale LPIPS 0.0877 → 0.0909 and blur 0.1147 → 0.1156 at slightly higher g. Noise improves (detail 27.46 → 26.86).
  - **Not validated beyond parity:** mode 2 (band gain also scaled by m) and the temporal path. Not installed in-game.
- Previous: P8 `01d913a405bcfee61e249001888b5d5d42321f5102fb9e8ceb25381546ae6e81` (immutable copy `bench/baselines/AcuityP8.fx`): P7 + the HQ/Fast soft-peak allowance gated by regional softness, saturate(2m − 1). See research log, H10/H11.
  - **Structure:** in mode 1, HQ and Fast now run the three statistics passes (as mode 2) but use m only for the gate. Strength stays absolute. Lite and modes 0/2 are as before, except that mode 2 HQ/Fast also gate.
  - **Validation:**
    - parity 168 + mode 2 + fixed + 5 temporal (SDR 2.3e-4, scRGB 0.0097); negative control without the gate fails (0.039);
    - compile 3828 rows, 0 errors;
    - 1276 D3DCompile entries, 0 warnings.
  - **BSDS test** (third use, frozen; [claude_test_p8_summary.json](claude_test_p8_summary.json)):
    - HQ composite 0.6977 → 0.6950: sharp LPIPS 0.0170 → 0.0142, detail 10.98 → 9.98.
    - Small costs: blur +0.0006 LPIPS / +0.18 detail; noise +0.0023 / +0.04; upscale +0.0003.
    - Fast 0.7045 → 0.7031. Lite and fixed modes unchanged.
  - **Side effects:**
    - Val sharp out-of-range overshoot 1.40 → 0.53 (indep 1.28 → 0.37).
    - Motion (val) MC 12.83 → 12.77.
    - Noise gain 1.031.
    - CGVQD XeSS 0.0668.
    - Blurred-grating probe at 0.26 cycles/px: HQ 0.54 → 0.44. This is shown fundamental (H12): that input is pixel-identical (≤ 2 code values) to a sharp grating that P7 overshot by 22%.
  - **Installed in Dawnwalker on 2026-12-01** with the user's OK. P7 is backed up to `bench/ingame_backup/Acuity_6d902f8d.fx`. ReShade auto-reloaded and compiled P8 cleanly on D3D12 at 06:40:39. D3D12 in-game timing (user-measured, 1440p, HQ):
    - Blocks 0.013, Cells 0.011, Scale 0.004, Restore 0.108 ms;
    - technique 0.170 ms GPU, the same total as P7 (0.170). The per-pass sum is 0.136 vs P7's 0.131.
    - The user's Scale texture shows m ≈ 0.5 (gate closed) over the left/centre of the DLSS frame and m ≥ 1 on the right.
    - In-game visual verdict pending (user testing at Strength 4).
  - **Desktop timing** ([claude_timing_p8_modes.json](claude_timing_p8_modes.json), median of 9, game closed), fixed / default / mode 2:
    - 4K: HQ 0.208 / 0.260 / 0.260; Fast 0.168 / 0.213 / 0.213; Lite 0.065 / 0.099 / 0.106 ms. RCAS 0.062 / 0.075, AMD CAS 0.081, original 0.102.
    - 1080p: HQ 0.055 / 0.068 / 0.074; Fast 0.044 / 0.063 / 0.058; Lite 0.017 / 0.033 / 0.034 ms.
    - Lite noise-floor cost at 4K ([claude_cost_noisefloor.json](claude_cost_noisefloor.json)): pass overhead 0.015, block statistics 0.013, lookup 0.007 ms.
- Previous: P7 `6d902f8d6e36a3def3ba7f3bd476344f560c637d2dcc81dc98813705dd3358b2` (P6 + SDR colour fix + gather cell pass). The details below are P7's unless stated.
  - **`ACUITY_ADAPTIVE=1` (default):** regional noise floor only; Strength is applied as set (max 4).
    - Two passes: Blocks (R32F mean |checker|, 1e6 if no site is inside) → Cells (R32F min via 16 `tex2DgatherR`).
    - The main pass reads the cells bilinearly.
  - **`=2`:** P5 regional strength (three passes). **`=0`:** fixed.
  - **SDR colour (P7):** `AcuityShift` adds the luma shift to R, G and B, limited to the RGB cube, in every tier. R−Y and B−Y are kept exactly.
    - It replaces chroma compression (HQ/Fast) and per-channel saturation (Lite).
    - Val HQ chroma_rmse on sharp images: 5.56 → 0.005. LPIPS and detail are equal or better in every family on val and indep.
    - See research log phase 6.
  - Grain support is (e² + 1e-12)/(e² + t² + 1e-12), continuous as t → 0.
  - **Validation:**
    - Parity: 168 spatial (max SDR 2.4e-4, scRGB 0.010), 9 mode-2 (1.3e-4), 6 fixed (8e-7), 5 temporal.
    - Compile matrix: 3636 rows, 0 failures.
    - 1212 D3DCompile entries with 0 warnings.
  - **Timing** ([claude_timing_p7_modes.json](claude_timing_p7_modes.json), median of 9, RTX 5070):

    | | 4K fixed / default / mode 2 | 1080p fixed / default / mode 2 |
    |---|---|---|
    | HQ | 0.212 / 0.250 / 0.261 ms | 0.051 / 0.066 / 0.068 ms |
    | Fast | 0.170 / 0.207 / 0.217 ms | 0.040 / 0.056 / 0.057 ms |
    | Lite | 0.065 / 0.102 / 0.105 ms | 0.016 / 0.030 / 0.031 ms |

    Same session: RCAS 0.063 / 0.075 (denoise), AMD CAS 0.082, original Acuity 0.102 ms at 4K.
  - **Motion, val, 60 FPS** ([claude_val_motion_p7.json](claude_val_motion_p7.json)):
    - MC error: HQ 12.83, temporal 12.28. Fixed is 13.10, mode 2 12.91, CAS 14.28, RCAS 14.75, original 14.72 / 13.64. The best stability of all methods.
    - Per-frame LPIPS: 0.046 vs original 0.043 (the original sharpens harder).
  - **Probes** ([claude_p7_probes.json](claude_p7_probes.json)):
    - Edges, ringing, halo and texture are identical to fixed.
    - Noise gain: HQ 1.033, Fast 1.043, Lite 1.043 (fixed 1.086–1.102).
  - **CGVQD** ([claude_cgvqd_full_p7.json](claude_cgvqd_full_p7.json)):
    - XeSS LPIPS: HQ 0.0670, Lite 0.0669 (input 0.0684; P5 0.0648; RCAS + denoise 0.0637).
    - NPPD 0.1610; ALSARR 0.1401.
  - **In-game frame offline:** mean |Δ| 1.05 code values at the user's Strength 3.
  - **Installed in Dawnwalker on 2026-12-01** with the user's OK. The game copy was already P6 `d2a4b7ea` (backed up to `bench/ingame_backup/Acuity_d2a4b7ea.fx`).
    - ReShade compiled P6 cleanly at 05:02. P7 compiles on next launch; D3D12 passed offline compile and warning checks.
    - User verdict pending.
  - **BSDS test, run once after freezing** (second use of the split, no tuning afterwards; [claude_test_p7_summary.json](claude_test_p7_summary.json)):
    - Composite: HQ 0.698, Fast 0.704, Lite 0.728. LumaSharpen 0.762, RCAS + denoise 0.772, original 0.778, AMD CAS 0.805.
    - Acuity adds 0 chroma error in every family.
    - vs original: detail error is much lower (sharp 11.0 vs 24.5, blur 23.7 vs 26.3), but LPIPS is higher at default strength.
    - At equivalent strength (val), P7 HQ dominates the original except HQ alias LPIPS; Lite matches there (research log, phase 7).
  - **Held-out confirmation (test):**
    - 28/29 competitor settings are dominated in all five families; the remainder is the RCAS 1.5 + denoise tie at 0.0004 ([claude_dominance_test_p7.json](claude_dominance_test_p7.json)).
    - Motion MC error: HQ 17.03 / temporal 16.45, best of all methods (competitors 18.2–19.5, original 19.13 / 17.69) ([claude_test_motion_p7.json](claude_test_motion_p7.json)).
    - D3D12 in-game, user-measured (2026-12-01): Dawnwalker, 2560x1440 output (DLSS 2x frame generation), HQ mode 1, Strength 2, ReShade statistics:
      - Blocks 0.016 ms, Cells 0.005 ms, Restore 0.110 ms;
      - technique 0.170 ms GPU, 0.036 ms CPU.
      - The D3D11 harness's HQ default, scaled by pixel count from 1080p, predicts ~0.117 ms, consistent with the per-pass sum of 0.131 ms. The 0.039 ms gap to the technique total is unattributed. It is probably ReShade's per-technique work, such as the backbuffer copy, but that was not measured.
  - **Indep vs original, equal strength** ([claude_h7_indep.json](claude_h7_indep.json)):
    - HQ beats the original on sharp, noise and alias (1.2) and on blur (1.6).
    - The original keeps the upscale LPIPS lead.
    - HQ overshoots the truth range more than the original (sharp 1.80 vs 0.90). The source is the peak allowance.
  - **H9 (peak-softness gate) rejected:** no better than uniform allowance scaling at equal blur cost. Peak overshoot is a strength-like trade-off.
  - **Open:** rerun `_cost.py` with the game closed (a run during gameplay was discarded).
  - **Temporal discriminator (H6) falsified with oracle motion.** It is no better than uniform relaxation, and worse on sharp input. The HF trade-off is set by blur severity, which a single frame estimates only ambiguously.
- P6 (`d2a4b7ea…`): same as P7 without the colour fix and the gather cell pass. Its val/indep/probe/CGVQD numbers are in [claude_p6b_val.json](claude_p6b_val.json), [claude_p6_indep.json](claude_p6_indep.json), [claude_p6_probes.json](claude_p6_probes.json) and [claude_cgvqd_full_p6.json](claude_cgvqd_full_p6.json).
  - Grain-support continuity fix: a 0.27 scRGB parity jump in mode 1.
  - `gpurun` `GPURUN_STATS_PASSES=2`.
- **Mirror:** `bench/candidate_ref.py` SHA-256 `67082c9ff7b744b96fd66ac3b2337845f32267b06b021e64e9cfcabb0b5d3e93` (P9: `BAND = (1.875, 3.0, 0.2)`, `None` gives P8; P8 mirror copy `bench/baselines/candidate_ref_p8.py`). Prototypes in `p9_proto.py` (their copied `analyze` runs with `BAND = None`). It also has the default-off research toggles GAMUT, SUPPORT_CURV, QUIET_POOL, PROT_* and PEAK_SOFT (H1–H6, H9); parity was rerun on this file (`claude_gpu_validation_mirror_h9.json`).
  - `ACUITY_ADAPTIVE` is an integer (0/1/2); set it in the environment or as `candidate_ref.ADAPTIVE`.
  - `GAMUT = "compress"` reproduces P6 colour.
  - The experiment toggles `SUPPORT_CURV` (H1), `QUIET_POOL` (H2) and `PROT_GAMMA` (H5) default to the shipping behaviour.
  - P7 parity ran on the mirror before these toggles were added. They are off by default, so outputs are identical by construction.
- **P5 (`86c3f70d`, now `ACUITY_ADAPTIVE=2`):**
  - Three small passes:
    - **Blocks:** 4 sites per 8×8 block → (overlap, TV, 2×2 checker, count).
    - **Cells:** 64 px → ratio R and the noise floor = min over blocks of checker/(2·count).
    - **Scale:** 3×3 median of R → m = clamp(1 + 4(R − 0.45), 0.5, 2).
  - The main pass does one bilinear fetch, then strength × m and grain threshold √(g² + nf²). See [METHOD.md](METHOD.md#regional-noise-floor-and-strength-acuity_adaptive).
  - `ACUITY_ADAPTIVE=0` is the `60aeb21` fixed-strength algorithm.
  - P5's validation (parity, compile and timing, `claude_timing_p5.json`) was at mirror `70d32467…`.
- **In-game (P5 history):** `86c3f70d` was installed in Dawnwalker (D3D12) on 2026-12-01 with the user's agreement; the previous `8c14b8a3` is backed up at `bench/ingame_backup/Acuity_8c14b8a3.fx`.
  - The user's preset: Strength 3.0 (the slider maximum), Stability 0, Overshoot 0.015, HQ, adaptive on by default. Effective strength is therefore 1.5 on sharp cells and up to 6 on soft ones.
  - **User feedback (2026-12-01): no visible difference on vs off; "too conservative".** ReShade compiled it cleanly.
  - Diagnosis from captures in `research/ingame/` (`_ingame.py`, `crop_compare.png`). The scene is DLSS 1485×836 → 2560×1440 with 2× frame generation, a night scene with mean luma 27/255.
    - Cell R is 0.20–0.31, median 0.26, below BSDS sharp photos (0.33). So m = 0.5 everywhere, and the user's Strength 3 acts as 1.5.
    - Offline mean |Δ| is 0.68 code values adaptive vs 1.13 fixed at Strength 3. The change is visible only when magnified and brightened.
  - **Domain shift.** CGVQD XeSS frames read m 0.53–0.91, and m does not rise with the upscale ratio (Park 1.5×: 0.78, 3×: 0.67). On game upscaler output the adaptive factor works as a strength reducer.
    - **But for fidelity this is right.** Constant-m sweep on CGVQD XeSS against the native references ([claude_cgvqd_msweep.json](claude_cgvqd_msweep.json), `_cgvqd_msweep.py`, default strength 0.8):
      - LPIPS is best at m = 0.5 (0.0640), against 0.0687 for none, 0.0677 at m = 1 and 0.1028 at m = 3.
      - texture_db is −1.18 for none and +0.02 at m = 0.5, i.e. the native texture energy. It reaches +3.8 dB at m = 3.
      - detail_rmse rises with any sharpening.
    - The user's Strength 3 on this content is about 2.5× the strength that best matches native rendering. Their request is for visible sharpening beyond native, an aesthetic preference.
- **Frozen references:**
  - Codex's candidate is `bench/reference/AcuityCandidate.fx` (`84e78d86…`); the original is `bench/reference/AcuityOriginal.fx` (`2357085f…`).
  - The independent set, `indep_data.py`, is `b444c4bd…`.
- **Superseded:** `c00150c5` (regional strength without median or noise floor) was never test-run.

## Held-out results for P5 (BSDS test, 48 × 23, run once after freezing)

Sources: [claude_test_p5_spatial.json](claude_test_p5_spatial.json), [summary](claude_test_p5_summary.json), [paired 95% CIs](claude_test_p5_ci.txt). The family columns are LPIPS; the composite is Codex's selection loss (lower is better).

| | Composite | Sharp Δ | Blur | Upscale | Noise | Alias | 4K / 1080p ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Acuity HQ (P5)** | **0.683** | 0.0119 | **0.1002** | **0.0809** | 0.1481 | 0.1842 | 0.281 / 0.079 |
| Acuity Fast (P5) | 0.686 | 0.0118 | 0.1016 | 0.0830 | 0.1499 | 0.1775 | 0.240 / 0.059 |
| Acuity Lite (P5) | 0.698 | 0.0086 | 0.1065 | 0.0889 | 0.1531 | **0.1711** | 0.103 / 0.031 |
| HQ / Fast / Lite fixed | 0.711 / 0.716 / 0.732 | 0.0214 | 0.1074 | 0.0847 | **0.1411** | 0.1857 | 0.218 / 0.054 (HQ) |
| LumaSharpen (best competitor) | 0.762 | — | — | — | — | — | 0.078 / 0.019 |
| RCAS 1.0 + denoise | 0.772 | 0.0087 | 0.1340 | 0.1166 | 0.1733 | 0.2112 | 0.078 / 0.018 |
| AMD CAS / ReShade CAS / NIS 0.5 | 0.805 / 0.797 / 0.989 | | | | | | 0.084 / 0.112 / 0.120 |

### P5 HQ vs fixed HQ (paired, 95% CI)

**Gains:**
- **Sharp content:** detail_rmse −5.1 [−5.8, −4.4], i.e. 12.3 → 7.2. Correct images are changed far less.
- **Blur:** LPIPS −0.0073 [−0.0087, −0.0058]; texture_db −4.10 → −3.81.
- **Upscale:** LPIPS −0.0038; texture_db −3.17 → −2.76.
- **Noise:** low_detail_rmse −0.85 [−0.88, −0.82], i.e. less amplified noise. Noise gain is 1.086 → 1.010.

**Costs:**
- Noise LPIPS +0.0069 [+0.0048, +0.0091].
- detail_rmse on upscale is +0.26 and on alias +0.71. Low-detail error on blur and upscale is +0.13 to +0.19.
- **Mild cases** are worse than fixed:

  | | P5 | Fixed | AMD CAS |
  |---|---:|---:|---:|
  | blur/mild | 0.0149 | 0.0092 | 0.0054 |
  | blur/taa | 0.0249 | 0.0170 | 0.0189 |
  | lanczos75 | 0.0431 | 0.0373 | 0.0466 |

- **Time:** +0.063 ms at 4K and +0.025 ms at 1080p.

P5 HQ beats LumaSharpen on LPIPS in every family, with CIs excluding 0. Its low_detail_rmse is better on sharp (−3.1) and noise (−4.7), and slightly worse on blur, upscale and alias (+0.2 to +0.45).

### CGVQD full frames (1024², 4 frames per clip)

Source: [claude_cgvqd_full.json](claude_cgvqd_full.json).

- **XeSS input scale, 12 clips (LPIPS):**

  | Input | P5 HQ | Fixed HQ | RCAS 1.0 + denoise | LumaSharpen | AMD CAS |
  |---:|---:|---:|---:|---:|---:|
  | 0.0684 | 0.0648 | 0.0673 | **0.0637** | 0.0665 | 0.0728 |

  Every sharpener raises detail_rmse above the input's 14.02 (P5 16.07, RCAS + denoise 15.36). P5 has the lowest low_detail_rmse of the sharpeners (5.58).
- **ALSARR shading:** every filter is worse than the input; P5 is the least bad.
- **NPPD low spp:** ReShade CAS 0.1595 vs P5 0.1627.

### Other P5 measurements

- **Probes, HQ:**
  - edge width 1.72 → 1.58 px, edge RMSE 4.71 → 4.13
  - overshoot 0.65% and halo 0 unchanged
  - noise gain 1.086 → 1.010 (preset 2: 1.139 → 1.025)
- **Probes, Fast:** ringing 0.056 → 0.082; preset-2 halo 0.10 → 0.18 px.
- **Texture probe:** 0.26 c/px drops 0.54 → 0.48 (regional estimate reads periodic texture as sharp).
- **HUD stress (prototype):** 0.0842, the same as `c00150c5`. TV^k weighting failed it.
- **Independent Kodak/Urban100, HQ (vs `c00150c5`):**
  - sharp Δ 0.0046 → 0.0038
  - noise low_detail 13.81 → 13.12
  - blur LPIPS 0.1134 → 0.1139
- **Motion (BSDS test, 11 sequences at 60 FPS):** sources are [p5](claude_test_motion_p5.json) and [fixed](claude_test_motion_fixed.json). The fixed rerun reproduces the earlier run exactly.
  - Mean MC error, fixed → P5: HQ 17.45 → 17.02, HQ temporal 16.81 → 16.35, Fast 16.90 → 16.59. Input is 15.03; the best competitor, LumaSharpen, is 18.21.
  - Most of the gain is render_noise (36.6 → 31.6). The other scenarios move within ±0.4: pan_slow and pan_fast are +0.2, thin geometry −0.4.
  - Mean LPIPS is 0.043 vs 0.042. It is worse on foliage, thin geometry and specular (mild content), better on noise and pans.
- **Frontier:** [figures_p5/frontier.png](figures_p5/frontier.png). Every adaptive tier beats every fixed tier and competitor at equal or lower 4K cost; adaptive Lite (0.103 ms) beats fixed HQ (0.218 ms).
- **Visual sheets:** [figures_p5/](figures_p5/). BSDS moderate blur: P5 HQ is best (LPIPS 0.018, dRMSE 12.7). RCAS and NIS visibly amplify grain. CGVQD XeSS: Acuity, CAS and LumaSharpen are close.

## Objective and user requirements

The `/goal` is a production-ready Acuity with meaningful, demonstrated gains in:
- detail recovery
- fidelity
- artifact resistance
- temporal stability
- GPU efficiency

These must be shown by benchmarks, independent validation and visual comparisons. Quantify the trade-offs; a composite alone is not enough.

The user's weakness list:
- HF and low-contrast texture vs RCAS/CAS
- over-conservatism
- soft/sharp/noise/alias discrimination
- severity range
- colour consistency
- temporal instability
- quality per GPU time

The user's preferences:
- Restore genuine information.
- Keep edge restoration and artifact resistance.
- Avoid overfitting; validate independently.
- Never fabricate. Be concise.
- In-game: fix heavy-preset shimmer algorithmically, never by reducing strength.

## Remaining weaknesses (measured)

1. **Severity adaptation vs user intent.** P6 (default) applies Strength as set. It does not cut strength on already-sharp content, so on benchmarks it scores like fixed strength (sharp-image detail error is about 12, against 7.6 for P5). P5 (mode 2) does cut, which is fidelity-optimal but read as "no effect" in-game. The severity cue itself is limited: R mixes content smoothness and severity (within-variant corr(log m*, R) ≈ −0.9), and no spatial cue tested resolves it (§6g).
2. **Low-contrast periodic texture:** not improved (it was worse under P5 at 0.26 c/px; P6 equals fixed). The "gain" RCAS/CAS show on texture is over-amplification, not information (§6a).
3. **Noise-family LPIPS:** P5 is +5% vs fixed although noise RMSE is better; P6 is within 0.002. The noise floor cores some real texture in noisy images.
4. **Fast-tier ringing:** rises under P5 only (m up to 2 on soft cells).
5. **Fixed overhead:** the stats passes. P6 uses two of them; see the timing section.
6. **CGVQD XeSS:** all sharpeners raise detail error; RCAS + denoise is marginally best on LPIPS.

## Next steps, in order

1. **In-game check of P9** (needs the user's OK to install; P8 is in the game now). Expect visible sharpening at Strength 0.8–1.6 on DLSS/XeSS output; check foliage shimmer.
2. **Fresh natural-photo final test:** the BSDS test split is spent (3 uses). A new set (e.g. DIV2K) needs the user's permission to download.
3. **Lite:** still P8 (no softness map, so no gate). A band-only Lite would need the third stats pass; untested.
4. **Validate mode 2 and the temporal path** with P9 beyond parity (motion benchmark through the GPU path).
5. **Open trade-off:** plain USM σ1 edges P9 on LPIPS/detail on XeSS/FRUC test at matched g, with more overshoot. A wider or two-scale band term is the next hypothesis (dev/val only).

## Pitfalls (see ENGINEERING.md)

- **Regional statistics need image-by-image runs.** Native atlases mix tiles. `native_baselines.stack()` handles this; the earlier `claude_val_motion_adaptive.json` is invalid.
- The `.fx` uses CRLF line endings. Edit it with the Edit tool only.

## Project history (one line each)

- **Phase 1 (Claude):** original 9-tap Acuity with temporal history.
- **Codex:** BSDS protocol, slope-overlap estimator, HQ and Fast tiers, frozen evaluation ([RESULTS.md](RESULTS.md)).
- **Phase 2 (Claude):** peak gate, green cue, compute temporal path, Lite tier, dominance ([RESULTS_CLAUDE.md](RESULTS_CLAUDE.md)).
- **Phase 3 (Claude):** oracle analysis; regional strength `c00150c5` ([RESEARCH_PHASE3.md](RESEARCH_PHASE3.md) §1–5).
- **Phase 4 (Claude):**
  - severity-cue study: TV^k, frame pooling and exp mapping were rejected
  - P5: median plus noise floor
  - atlas fix
  - BSDS test, CGVQD full frames, visuals (§6)
- **Phases 5–8 (Claude):** absolute strength (P6), colour fix (P7), regional soft-peak gate (P8).
- **Phase 9 (Claude):** gain-budget and spectral-oracle audit, matched-intensity Pareto benchmark (`_p9_pareto.py`), new real-render splits (`p9_data.py`), band term (P9).
