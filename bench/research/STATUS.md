# Acuity: current status and handoff

Last updated 2026-12-01 (Claude, phase 9: P11 = band term in Lite; P10 = band term with Fine-pattern protection; weakness register). Update this file whenever the shader, the baselines or the priorities change.

## Shipping shader state

- `E:\sharpening\Acuity\Acuity.fx` SHA-256 **`5f78aa3076dd6b7860dd9e1fb2b3b1b89ee5a0603e61b3e5a558d0b70751d583`**. **"P15"** = P14 + opt-in `ACUITY_LITE_FAST_BAND=1` (H25 4-fetch Lite band; default 0, default output bit-exact vs P12/P14, `claude_equiv_p15_vs_p12.json`; define-on parity 48 Lite cases vs the mirror's `LITE_KERNEL` within allowance, negative control fails 15/48, `_fastband_parity.py`, `claude_gpu_validation_fastband.json`; both builds compile 3924 / 0 errors and 1308 D3DCompile / 0 warnings; timing `claude_timing_variants_p15.json`). P14 `b50b4a21…` = P12 + debug views 3 (regional softness gate, saturate(2m − 1)), 4 (regional noise floor, white = 8 codes) and 5 (limiter attenuation 1 − |limited|/|raw|) (W18), in the PS (HQ, Fast, Lite) and the compute history path. (P13 `2a27640a…` had view 3 only, never shipped.) Mirror `candidate_ref.py` `3988e339…` (adds `debug_value`, `LAST_CLIP`, the H25 toggle `LITE_KERNEL`, default None). Parity 240 spatial + 5 two-pass cases within allowance (`claude_gpu_validation_p14.json`; views 4/5 read regional values through hardware bilinear, allowance 1 / 2 codes; measured max 0.13 / 1.2 codes at isolated pixels, mean ≤ 7e-5); compile 3924 / 0 errors, D3DCompile 1308 / 0 warnings; all other output bit-exact vs P12 on real frames (`claude_equiv_p14_vs_p12.json`); timing −2.9 to +0.4% (`claude_timing_variants_p14.json`). P12 baseline `bench/baselines/AcuityP12.fx`.
- Previous: P12 `4ae6979195eb8392518dcb08cdb2872f3ada4d13716dd68de9c4cac872373ff9`. **"P12"** = P11 with optimization O1 (performance only, output bit-exact on UNORM back buffers). It removes the `saturate` on back-buffer reads in AcuityFinite (non-scRGB), AcuityLuma, AcuityCue and the Block-pass green gathers, because SDR/HDR10/HLG back buffers are UNORM and already in [0, 1]. It also puts the debug view behind a uniform `[branch]`. Mirror unchanged. P11 baseline: `bench/baselines/AcuityP11.fx` (from HEAD, SHA verified).
  - **Tools:** RTI fxstat + RGA 2.15 (gfx1100): HQ main COST 456 → 397, Block pass 180 → 152 (`claude_rti_baseline_p11.json`, `claude_rti_o1.json`). Summed over all passes on the production SHA: SDR HQ A1 1603 → 1516, Fast A1 1536 → 1457, Lite A1 1356 → 1289; PQ/HLG −67 to −88; compute and temporal −34; scRGB unchanged (it keeps its clamps); A0 Lite 138 → 123. Perf and normal mode move alike. No scratch anywhere; the 221-VGPR maximum is the Cell pass (1/64 resolution). SweetOpt found nothing else that holds over the full input range (`bench/ext/sopt-out/`).
  - **Equivalence:** numpy 8/10-bit sweep, 0 difference. GPU, real 8-bit FH6 and Dawnwalker DLSS frames, every tier × A0/1/2, compute, both debug views, S0/S4, preset 3: max 0 codes (`claude_equiv_o1.json`). Parity 188 cases, per-colour-space maxima identical to P11 (`claude_gpu_validation_o1.json`). Compile 3924, 0 errors; 1308 D3DCompile, 0 warnings.
  - **RTX 5070, D3D11, median of 11, interleaved** (`claude_timing_variants_o1.json`, `_perf.json`). At 4K: HQ fixed/default 0.207/0.307 → 0.195/0.281 ms (−6/−8%); Fast 0.166/0.258 → 0.152/0.236 (−9/−8%); Lite 0.064/0.176 → 0.060/0.175 (−6/−0.4%). At 1080p: HQ −6%, Fast −5 to −8%, Lite fixed −12%. Performance mode: HQ −8/−10%, Fast −9/−8%, Lite fixed −9%, Lite default ±1%.
  - **H24 (W16 HUD, band gain × c0²/(c0² + contrast²)) rejected:** halves synthetic-HUD change at matched g, but loses on real renders at matched g (XeSS dev tie/loss with more overshoot, Lite worse, FH6 dev LPIPS +0.0014 to +0.002). See WEAKNESSES W16.
  - **Temporal (W9, FH6 dev, real FSR 4.1.1 sequences):** at matched g ≈ 1.21 HQ amplifies high-frequency frame differences least of all sharpeners (1.37 vs USM 1.43, AdaptiveSharpen 1.51, LumaSharpen 1.75, P8 S4 2.16); the temporal history changes it by < 1%. Confirmed once on FH6 test (`claude_p13_w2_temporal_fh6_test.json`: 1.37 vs USM 1.44, AdaptiveSharpen 1.53, LumaSharpen 1.79, P8 S4 2.17). See WEAKNESSES W9.
  - **H25 (W17, 4-fetch Lite band kernel) rejected:** −15% Lite default time, but +0.001 to +0.003 LPIPS at matched g on sharp-reading sets (val XeSS +0.0024) with more high-band gain. Mirror toggle `LITE_KERNEL` (default None). Variant `bench/ext/opt/Acuity_h25.fx`.
  - **W15 (Gaussian splats) diagnosed as a limit:** splat references are as smooth as the inputs (high/mid ratio 0.0071 vs 0.0066), so every sharpener worsens LPIPS; such inputs are spectrally indistinguishable from heavy blur, where restoration is right. Split `splat_dev` (Clothes) / `splat_test` (Dock, unused for selection) in `p9_data.py`.
  - **W16 (HUD) recorded as a single-frame limit:** H24 rejected; a plateau cue catches 35% of HUD edges at 8% scene false positives (`_w16_cue.py`). README now points to mask-based HUD protection.
  - **W8 (Lite adaptive cost) diagnosed** (`claude_timing_breakdown_o1.json`, `_time_breakdown.py`). At 4K: Lite fixed 0.058 ms, plus 0.032 for the three statistics passes, plus 0.079 for the regional read and band term in the main pass (8 extra fetches), giving 0.169. The statistics passes are not the bottleneck (about 0.03 ms in every tier). Rejected: O2 (`tex2Dlod` offsets instead of `tex2Dfetch`), +28 to +35% on HQ. O3 (`[flatten]` on Lite's band branch, so its 8 fetches issue without waiting for the regional read): Lite default +1.8 / +2.9 / +2.0% at 4K / 1440p / 1080p (`claude_timing_variants_o3.json`; HQ control unchanged, ±2% noise). The 8 band fetches are the minimum for the [.1 .1 .6 .1 .1]² kernel given the 5 Lite taps, so cutting Lite's band cost means a different kernel, which is a quality change and needs the full validation.
- Previous: P11 `5d5b799b9b2c3ac19dfe96cf03d25b199332a0667a9ca9eacfaa86d92dfe4fbd`. **"P11"** = P10 + the band term in Lite (H17, W6). With `ACUITY_ADAPTIVE` ≥ 1 every tier now runs the three statistics passes. Lite blends its 5-tap term toward K·S·(1 − P′·ν_lite)·(Y − blur₅ₓ₅) where the region reads sharp (K = 4, P′ = Lite protection, 3× noise-floor support, same range limit). HQ and Fast are unchanged from P10. Mirror `candidate_ref.py` `51059a55…` (adds the H21/H22/H23 research toggles `LIMIT_POOL`, `GATE_OPEN`, `BAND_SIGMA`, shipping defaults; output identical to `b466bb18…`). Baselines: `bench/baselines/AcuityP10.fx` (rebuilt from the working tree, SHA verified `0c0ae012…`), `candidate_ref_p10.py` (`9158207a…`).
  - **Validation:** parity 188 cases (spatial, regional, fixed, two-pass), all within allowance (max SDR 5.7e-4; scRGB 0.018 is the bilinear-m allowance). Compile 3924 rows, 0 errors; 1308 D3DCompile entries, 0 warnings. Harness: `candidate_gpu.py`, `compile_matrix.py`, `warning_check.py` now expect the Scale pass for Lite.
  - **Timing** ([claude_timing_p11_modes.json](claude_timing_p11_modes.json), median of 9, P10 in the same session): Lite default 4K 0.170 ms (P10 0.098), 1080p 0.046 (0.030). Mode 2 the same; fixed 0.064 unchanged. HQ 0.293 and Fast 0.258 unchanged. A cheaper 4-fetch kernel (H17c, 0.143 ms) was 1–2% worse on detail RMSE on every real-render family, so it was not shipped.
  - **Selection** (Lite default vs P10 Lite; [claude_p11_h17c_dev.json](claude_p11_h17c_dev.json) and the `_val`/`_bsds_val` files):
    - dev XeSS: g 1.133, detail 16.41, LPIPS 0.0654 vs 1.092 / 16.78 / 0.0672.
    - val: 1.145 / 22.51 / 0.0743 vs 1.094 / 23.40 / 0.0771 (P10 Lite at S2.0: 1.172 / 30.45 / 0.1088).
    - BSDS: sharp better, soft families equal (the gate passes P10 Lite through), TAA worse (0.0360 vs 0.0269).
  - **Real-render test (third use of this split; first for Lite; [claude_p11_test.json](claude_p11_test.json)).** Lite default vs P10 Lite default (g / detail / LPIPS / oor):
    - XeSS: 1.118 / 12.62 / 0.0365 / 1.55 vs 1.088 / 13.18 / 0.0371 / 1.52.
    - spp: 1.078 / 28.86 / 0.1563 / 10.85 vs 1.038 / 31.24 / 0.1689 / 11.23. The best of all sharpeners on spp.
    - FRUC: 1.135 / 12.59 / 0.0422 / 1.24 vs 1.095 / 12.82 / 0.0430 / 1.21.
    - USM σ1 and LumaSharpen 0.65 are about equal or better on XeSS/FRUC at matched g (W4).
  - **Indep** ([claude_p11_indep.json](claude_p11_indep.json)): sharp better (LPIPS 0.0112 at g 1.124 vs 0.0116 at 1.065); noise better (0.1417 vs 0.1427 at higher g). Worse: TAA8 0.0391 vs 0.0329, upscale +0.003 to 0.004, blur +0.002, alias +0.001 (W3).
  - **Fresh real-render split, run once on frozen P11** (`p9_data.py` `fresh`: the 14 CGVQD clips no earlier phase evaluated; [claude_p11_fresh.json](claude_p11_fresh.json)). g / detail / LPIPS / oor:
    - Path-traced NPPD 8 spp (2 clips): HQ default 1.155 / 23.55 / 0.1501 / 2.82. P8 cannot pass g 1.104 (Strength 4: 29.67 / 0.1643). At similar g: LumaSharpen 1.25 1.154 / 24.91 / 0.1519; USM σ1 a0.5 1.190 / 23.97 / 0.1513; CAS 0.5 1.138 / 25.62 / 0.1495.
    - ALSARR shading budget (4): HQ default 1.115 / 18.29 / 0.0834 / 0.91, Lite default 1.093 / 17.94 / 0.0827. P8 maxes at g 1.024 (Strength 4: 21.54 / 0.1000). Competitors at g 1.09–1.10: USM a0.25 18.62 / 0.0872, CAS 0.25 21.21 / 0.1044. Best of all methods.
    - Matched P8 across all three families: P8 HQ was run at Strength 0.8/1.6/2.4/3.2/4 and with protection 0. On NPPD and ALSARR, no P8 setting reaches P11's default g, and at P8's highest g P11 has lower error (NPPD P8 s4 1.104 / 29.67 / 0.1643 vs P11 Lite 1.119 / 23.20 / 0.1503). On splats P11 = P8 at every Strength (identical rows).
    - **Gaussian splatting (8; new weakness W15):** these read as soft, so the gate keeps the pixel-scale term and P11 = P8: HQ default 1.138 / 13.29 / 0.1079, high-band gain 2.19. At matched g, USM a0.5 (1.183 / 11.94 / 0.0960), LumaSharpen 0.65 (1.137 / 11.71 / 0.0958) and CAS 0.25 (1.148 / 12.35 / 0.0985) are better.
  - **Probes** ([claude_p11_probes.json](claude_p11_probes.json)): flat-noise gain 1.008 / 1.023 / 1.067 at S 0.8 / 1.6 / 4 (P10 Lite 1.043 / 1.092 / 1.198). Edge and texture probes unchanged.
  - **Motion of P10** (val, 60 FPS, GPU path; [claude_val_motion_p10.json](claude_val_motion_p10.json), [mode 2](claude_val_motion_p10_mode2.json)): MC error default 12.73, temporal 12.20, mode 2 12.87 / 12.24 (P8 12.77 / 12.23). No regression (W7). HQ is unchanged in P11.
  - **Installed in Dawnwalker 2026-12-01 with the user's OK** (replaced an unreleased P9 dev build `b170061e…`, backed up in `E:\sharpening\installed_backups\`). User preset: HQ, `ACUITY_TEMPORAL=1`, Preset 4 (effective Strength 1.45; the file was restored after capture).
  - **DLSS vs native, Dawnwalker 1440p (user captures 2026-12-01; `dlss_data.py`; [claude_p11_dlss_test.json](claude_p11_dlss_test.json), `_pooled`).** 6 scenes, DLSS Balanced (input) vs DLAA (reference), frame generation off; 35 of 48 512² tiles pass the FH6 alignment rule; run once on frozen P11. DLAA has only 0–6% more mid-band and 9–26% more high-band amplitude than DLSS Balanced, so there is little to recover and every sharpener moves away from native (input LPIPS 0.0589, detail 7.84). At matched g:
    - g 1.10: P11 0.0628 / 8.62 vs P8 0.0857 / 11.34 (P8 needs S2.4–3.2; its maximum at S4 is g 1.12, LPIPS 0.1002). P11 S0.8: g 1.181, 0.0696 / 9.59, high-band 1.20.
    - g 1.15 / 1.20: P11 0.0670 / 9.22 and 0.0720 / 9.89 vs USM σ1 0.0696 / 9.19 and 0.0757 / 9.70; P11 has lower LPIPS, high-band gain (1.23 vs 1.41) and overshoot (oor 3.70 vs 4.25), USM slightly lower detail RMSE (W4). LumaSharpen 0.65 (g 1.19) 0.0823, CAS 0.25 (1.20) 0.0905, NIS 0.25 (1.17) 0.0898, RCAS 0.5 (1.23) 0.0978.
  - **In-game at 1440p** ([claude_p11_ingame_1440p.json](claude_p11_ingame_1440p.json)): the user's preset (Preset 4) gives scene mid-band gain 1.27–1.29 on DLSS Balanced and 1.25–1.28 on DLAA, high-band 1.33–1.36, p99 change ≈ 12 codes.
    - **H23, Gaussian band kernel (rejected; `claude_p11_h23_{dev,val,fh6_dev}.json`).** USM-like 5×5 separable Gaussian high-pass (σ 0.8/1.0/1.2, same 25 taps) instead of the [0.1, 0.1, 0.6, 0.1, 0.1] kernel. At matched g 1.20 every σ is worse than ship, more so for smaller σ (more near-Nyquist gain): dev XeSS LPIPS 0.0681–0.0738 vs 0.0670, val 0.0795–0.0882 vs 0.0779, FH6 dev 0.1464–0.1516 vs 0.1449, with higher high-band gain. The shipping kernel's low Nyquist response is right; W4 is not a kernel-shape gap.
  - **FH6, fresh independent real-render data (FSR 4.1.1 vs native TAA; `fh6_data.py`; [test](claude_p11_fh6_test.json), [dev](claude_p11_fh6_dev.json), pooled `_pooled.json`).** Downloaded with the user's OK (Hugging Face Botya/FH6-Temporal-Upscaling-Benchmark, CC BY-NC 4.0, 701 MB, `bench/ext/fh6`, not redistributed). Forza Horizon 6, 480×480 crops; reference aligned by our own phase correlation, frames with shift > 1 px or low-pass RMSE > 6 codes rejected (rule fixed before any method ran), 8 frames per clip. Splits: dev Clips 01–03, test Clips 05/06/08 (Clip 04 "Failed" excluded). The test split was run once on frozen P11. Results (test, pooled; g / LPIPS / detail / high-band gain / oor):
    - Input 1.000 / 0.1457 / 14.10 / 1.00 / 2.92. **P11 HQ S0.4 1.128 / 0.1420 / 14.59 / 1.20; S0.8 1.214 / 0.1451 / 15.34 / 1.46 / 3.44**; Lite S0.8 1.162 / 0.1434 / 15.03.
    - **P8 HQ S4 (its maximum) 1.212 / 0.1919 / 20.75 / 2.87 / 3.97.** At g 1.20: P11 0.1445 / 15.22 vs P8 0.1827 / 19.81, USM σ1 0.1493 / 16.07 (oor 4.00). AdaptiveSharpen 0.5 1.244 / 0.1486 / 16.10; LumaSharpen 1.25 1.231 / 0.1636; CAS 0.5, RCAS 0.5, NIS 0.25 (g 1.15–1.17) 0.152–0.163.
    - P11 is the only sharpener here that lowers LPIPS below the input at visible intensity, and it beats every competitor and P8 at matched g on LPIPS, detail error, high-band gain and overshoot. Dev clips agree (g 1.20: P11 0.1449 / 15.68, USM 0.1494 / 16.49). Caveats: the reference is native TAA, not a supersampled ground truth, and residual local misalignment (low-pass RMSE 3–5 codes) adds the same noise to every method.
  - **In-game (Dawnwalker, D3D12, DLSS, HQ, `ACUITY_TEMPORAL=1`; [claude_p11_ingame.json](claude_p11_ingame.json), `_p11_ingame.py`).** 12 exact before/after pairs from ReShade `SaveBeforeShot` (cutscenes, dark: mean luma 0.10; swap chain 1280×720 in this session). Mean per setting, after vs before (g_mid / g_hf / change RMS ×1000 / p99 |Δ| codes / overshoot px ≥ 2 codes):
    - Custom S0.80 (3 pairs): 1.198 / 1.159 / 2.8 / 2.3 / 0.000.
    - Preset 4 (S1.45, 4 pairs): 1.343 / 1.372 / 4.7 / 4.5 / 0.001.
    - Custom S1.63 (3 pairs): 1.307 / 1.314 / 8.3 / 7.6 / 0.001.
    - Custom S4.00 (2 pairs): 1.442 / 1.874 / 9.1 / 9.9 / 0.006.
    - Spectral gain is larger than offline (real-render test g 1.12 at S0.8), but these frames are dark, so absolute changes are small. At 2× zoom ([crop](ingame/p11/crops_before_after.png)) S0.8 is subtle, S1.45–1.63 visibly crisper, S4 crunchy with dark edge outlines (ear rim, pair 12). Not yet judged by the user; gameplay (not cutscene) frames, foliage shimmer and HUD not captured.
    - **Gameplay (2 frames with HUD, town and rooftop at night; [claude_p11_gameplay.json](claude_p11_gameplay.json), `_p11_gameplay.py`, [crops](ingame/p11/gameplay_crops.png)).** In-game S4 pairs match the mirror (corr 0.994–0.995). Offline at the same settings, scene mid-band gain / high-band gain:
      - P11 S0.8 1.13–1.19 / 1.20–1.23; Preset 4 1.19–1.27 / 1.33–1.40; S4 1.23–1.33 / 1.52–1.63.
      - P8 S0.8 1.04 / 1.25–1.26; Preset 4 1.06–1.07 / 1.44–1.45; **S4 1.07–1.08 / 1.78–1.81**.
      - **P11 at the default S0.8 exceeds P8 at Strength 4 in mid-band gain, with much lower high-band (noise/alias) gain.** HUD change RMS: P11 S0.8 4.9–5.0 codes vs P8 S4 7.8–8.2. Visually (2× crops): P11 S0.8 crisper roof tiles and foliage; P8 S4 jaggy, dotted edges with less texture gain; HUD text clean in all.
      - **User verdict (2026-12-01, playing at Preset 4):** "the sharpening is clearly visible and no foliage shimmer in motion." Not covered: 1440p output (the game ran at 1280×720).
    - **The offline mirror reproduces the game** ([claude_p11_ingame_repro.json](claude_p11_ingame_repro.json)): SDR spatial path on the Before PNG vs the in-game change, correlation 0.98–0.99 and norm ratio 0.98–0.99 at S1.63/S4 (0.89–0.94 at S0.8, where the temporal history matters more). The HDR10 interpretation fits worse, so the game's 10-bit buffer is SDR-coded. Captured game frames can now serve as offline test inputs (no reference, so artifact/intensity measures only).
    - **The gate sends the game to the band term** ([claude_p11_ingame_gate.json](claude_p11_ingame_gate.json)): mean softness weight w 0.13; 10 of 12 frames have 76–93% of pixels at w = 0. The S4 ear outline is band-term output.
    - **H21, pooled limiter (rejected; [dev](claude_p11_h21_dev.json), [val](claude_p11_h21_val.json)).** On the game frames 67–78% of active pixels sit at ≥ 90% of the range limit at S4 (39–50% at S1.63, ~30% at S0.8), so the limiter acts like a toggle filter. Sharing its attenuation over a 3×3/5×5 neighbourhood (max or RMS) keeps the correction locally linear but removes most of the gain (frame g 1.36 → 1.04 at S4), and at matched g it is no better: val XeSS g 1.20 LPIPS 0.0791–0.0837 vs ship 0.0784; dev XeSS 0.0681–0.0701 vs 0.0670. The per-pixel clipping is not the fidelity problem; S4's look is its intensity (g ≈ 1.4, past the spectral oracle's recoverable gain), and USM at that intensity is worse (val g 1.25: 0.0926 vs 0.0861).
    - **H22, later-opening or no softness switch in HQ (rejected; `claude_p11_h22_{dev,val,bsds_val}.json`).** At matched g 1.20, band everywhere vs ship: real renders equal or better (val XeSS LPIPS 0.0770 vs 0.0779, detail 22.01 vs 23.27, high-band gain 1.23 vs 1.39; dev XeSS 0.0673 vs 0.0670, detail 15.92 vs 17.37; NPPD/ALSARR equal), but BSDS soft families much worse (blur 0.1505 vs 0.1200, TAA 0.0457 vs 0.0326, upscale 0.1242 vs 0.0861, alias 0.1977 vs 0.1703; sharp better 0.0270 vs 0.0399). m0 = 0.75 keeps the real gain with smaller losses (blur 0.1279, upscale 0.0971, TAA 0.0383). The switch stays: the real-render gain is small because real frames already read sharp, and the synthetic losses are large. FH6 dev (`claude_p11_h22_fh6_dev_pooled.json`) agrees: at g 1.20 band everywhere 0.1444 / 15.47 vs ship 0.1449 / 15.68. **Trade-off settled:** across CGVQD dev/val and FH6 the switch costs ≤ 0.001 LPIPS on temporal-upscaler output and saves 0.03–0.04 on blurred and spatially upscaled content (which plain resolution scaling also produces in games), so it stays.
- Previous: P10 `0c0ae012427bfc49cc8bad9f1b858bddb7eff096ba23685721038f05cc6b0d91`. **"P10"** = P9 with the band gain K·S·(1 − Stability·Nyquist), K = 4 (H19). The band term now shares the pixel term's fine-pattern protection, so the Fine-pattern protection slider works everywhere (W1). Mirror `candidate_ref.py` `9158207a…` (`BAND = (4.0, 3.0, 0.2)`). Baselines: `bench/baselines/AcuityP9.fx`, `candidate_ref_p9.py`.
  - **Validation:** parity 168 + mode 2 + fixed + 5 temporal (SDR 5.7e-4, scRGB 0.018, within the bilinear-m allowance); negative control (P9 mirror) fails. Compile 3828/0; 1276 D3DCompile entries, 0 warnings.
  - **Timing** ([claude_timing_p10_modes.json](claude_timing_p10_modes.json)): same as P9. 4K default HQ 0.293 (P9 0.293, P8 0.255), Fast 0.259 (P9 0.255, P8 0.212). 1080p HQ 0.077, Fast 0.067.
  - **Selection** (dev XeSS / val xess_synthetic, HQ default vs P9 at near-equal g):
    - dev: g 1.179, detail 16.79, LPIPS 0.0652, oor 1.85, high-band gain 1.46 vs 1.182 / 17.18 / 0.0658 / 2.00 / 1.53;
    - val: 1.204 / 23.39 / 0.0784 / 4.23 vs 1.209 / 24.25 / 0.0814 / 4.59. Also better than USM σ1 a0.5 (1.205 / 23.87 / 0.0842 / 5.67).
  - **Real-render test (second use of this split, once for P10; [claude_p10_test.json](claude_p10_test.json)):** better than P9 on all three families at about equal g.
    - XeSS: 12.72 / 0.0394 / 1.92 vs 13.17 / 0.0406 / 2.06.
    - spp: 30.45 / 0.1616 / 11.24 vs 31.62 / 0.1653 / 11.53.
    - FRUC: 13.02 / 0.0492 / 1.81 vs 13.60 / 0.0505 / 1.98.
    - Plain USM σ1 a0.5 still leads on XeSS and FRUC at matched g (W4).
  - **Probes** ([claude_p9_h19_probes.json](claude_p9_h19_probes.json)):
    - Noise gain at protection 0 / 0.73 / 1: 1.070 / 1.020 / 1.004 (P9 constant 1.033).
    - Sharp grating 0.26 c/px at protection 1: 1.029 (P9 1.071).
    - Edges identical.
  - **BSDS val:** sharp better (LPIPS 0.0271 vs 0.0287, oor 0.75 vs 0.91); TAA worse (0.0299 vs 0.0268); upscale +0.0007; noise LPIPS +0.0009 with lower detail error; blur and alias equal.
  - **Indep** ([claude_p10_indep.json](claude_p10_indep.json)): sharp better (0.0172 vs 0.0187); TAA8 worse (0.0318 vs 0.0286); the rest within ±0.0015.
  - **Strength response saturates** (W10, val P9): g 1.14 / 1.22 / 1.28 / 1.31 / 1.36 / 1.40 at S 0.4 / 0.8 / 1.2 / 1.6 / 2.4 / 4. H16 (looser limiter) buys intensity but not quality at matched g, so it was rejected.
  - Not installed in-game. Motion (GPU path) measured under P11 above.
- Previous: P9 `532d605975790c2eb75292db7da66b2d35319cf94263e953c0ed0dabb4a9f0ec`. **"P9"** = P8 + a band term in HQ/Fast regional modes (research log, phase 9; [METHOD.md](METHOD.md#band-term-p9)).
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
  - **Independent Kodak/Urban100** (frozen `indep_data.py` degradations, matched g; [claude_p9_indep.json](claude_p9_indep.json)). Detail / LPIPS / oor:
    - Sharp: P9 default g 1.160, 17.01 / 0.0187 / 0.58. Best at matched g (LumaSharpen 1.25 g 1.142: 17.01 / 0.0349 / 6.67; USM σ1 a0.5 g 1.210: 18.73 / 0.0273 / 7.05; CAS 0.5: 24.09 / 0.0462 / 9.80). P8 cannot reach g 1.08.
    - Noise: mixed vs P8. P9 g 1.149: 31.16 / 0.1364 / 1.98; P8 s1.6 g 1.158: 32.66 / 0.1341 / 2.31 (better LPIPS, worse detail and overshoot). Competitors ≥ 0.157.
    - Blur: P9 = P8 (gate open): 31.76 / 0.1439 vs 31.82 / 0.1435.
    - **Regressions:**
      - TAA8 (8-tap jitter blur): P9 g 1.175, 17.03 / 0.0286 vs CAS 0.5 (g 1.188) 15.65 / 0.0184, LumaSharpen 1.25 16.16 / 0.0181, P8 s1.6 (g 1.216) 16.08 / 0.0221. This mild blur reads as sharp, so the band term replaces the better pixel-scale term. On real XeSS/FRUC output the band term wins, so synthetic TAA blur and real temporal upscaling disagree here.
      - Upscale: P9 0.0893 vs P8 0.0852 at default; at g ≈ 1.25, P9 S1.6 0.0816 vs P8 s1.6 0.0757.
      - Alias: P9 0.0967 vs CAS / RCAS / USM 0.085–0.086 at similar g, with lower overshoot (0.35 vs 0.72–1.47). P8 has the same gap (0.0950).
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

The open weaknesses are tracked in [WEAKNESSES.md](WEAKNESSES.md) (W1–W14).


1. **In-game P11, user judgement:** P11 is installed; measured cutscene pairs are above. Still needed: the user's visual verdict, gameplay frames at the usual 1440p output, foliage shimmer in motion, HUD/text, and whether S4's edge outlines need an algorithmic fix (W8, W10).
2. **Fresh final tests:** BSDS test (3 uses) and the CGVQD test (3 uses) are spent; FH6 test has 1 use (P11). Dawnwalker DLSS/DLAA test has 1 use (P11).
3. **W3 (synthetic TAA/upscale regressions in HQ and Lite):** needs a cue that separates real reconstruction output from linear blur.
4. **W4:** plain USM σ1 edges Acuity on LPIPS on XeSS/FRUC test at matched g, with more overshoot.
5. **W2:** probes done (text crisper, ~2× P8's change near glyphs, no halo; aliasing no worse than P8); in-game HUD check pending.
6. **Repository:** policy in CLAUDE.md/AGENTS.md; run `python tools/repo_audit.py` each milestone. The tracked tree is 124.5 MiB (two Codex frozen files over 10 MiB). `.git` holds 6.0 GiB of unreachable local objects from an earlier reset: reclaimable only by the owner (`git reflog expire` + `git gc --prune`).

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
- **Phase 9 (Claude):** gain-budget and spectral-oracle audit, matched-intensity Pareto benchmark (`_p9_pareto.py`), new real-render splits (`p9_data.py`), band term (P9), its fine-pattern protection (P10) and Lite band (P11).
