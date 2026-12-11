# Acuity: current status and handoff

Last updated 2026-12-10 (Claude: **P21 in production**: `Acuity.fx` = P21 `0e635202…` = P20 + supported-peak ceiling (HQ) + tangent-detail skip below its Strength ramp ([P21_RESEARCH.md](P21_RESEARCH.md)); baselines P16–P21 frozen in `bench/baselines/`). Update this file whenever the shader, the baselines or the priorities change.

## P22 cycle (in progress since 2026-12-10). Component 1 in production: scRGB highlight tail

Goal (owner, 2026-12-10): P22 must beat P21 overall on gameplay restoration, judged on the totality of evidence under the revised acceptance rules in CLAUDE.md (no single-metric veto; reopened: C4/c4m/C1/D2 confidence, motion-compensated history, T1/T7 growth bias, S1/ps peak support, M1/M1q/N2/X1, tangent/shock/colour, W28 edge asymmetry). P21 stays the frozen baseline (`bench/baselines/AcuityP21.fx`).

**Production `Acuity.fx` = P21 + scRGB tail (P22a), SHA-256 `281da1adcaf11a5ad789ea5cf022e172936a20126cb3d280e90c3e23dd732969`** (= `bench/experimental/AcuityP22a.fx`; research variant `ext/p21work/AcuityP21v_sclog.fx` = P21x `X_PEAKMODEL=1 X_TDSKIP=1 X_SCLOG=1`). P22 = P21 + H15; scRGB only.
- **H15, `ACUITY_SCRGB_TAIL` (default 1):** scRGB working luma keeps √Y/(1+√Y) up to 80 nits and continues as 0.5 + ln(Y)/8 above (C1 join). Cause found (W28): linear-light blur skews highlight edges under the old flattening tail, and the dark side was barely restored (500 nits: 0.008 of 0.038 needed). H11 levels probe, PQ-code RMSE after Acuity, P21 → P22 (HDR10): 50 nits 7.30 → 7.17 (6.79), 500 nits 9.81 → 7.94 (7.88), 2000 nits 9.66 → 6.47 (6.64); ≤ 5 nits identical; overshoot ≤ P21; no non-finite / negative output. Real scRGB sets (SDR-range content at 203 nits, equal Strength, `claude_p21_hdr_sclog.json`): LPIPS within ±0.05% (gameir +0.04 / +0.05%, arm −0.05%), colour error unchanged, closer to the SDR result on every set. Cost (scRGB only, tile ×4 so most pixels exceed 80 nits, worst case, `claude_p21_time_sclog.json`): +7 to +14% (4K HQ default 1.004 → 1.081 ms); SDR / HDR10 / HLG compile to identical code.
- **Verification:** reshadefxc HLSL identical to P21 for spaces 1, 3, 4 on all tiers and for scRGB with `ACUITY_SCRGB_TAIL=0`; production vs research variant (scRGB pixel path) max 3.8e-5; GPU (TANGENT 0 copy) vs mirror (`candidate_ref.SCRGB_TAIL`) max relative 2.7e-3, as P21's own 2.5e-3; compile matrix 4116 / 0 failed; D3DCompile 1372 / 0 warnings. Not run for P22: RTI / RGA sweep (SDR code unchanged), Performance Mode timing, compute / temporal path in scRGB on the GPU harness (unsupported by `acuity_gpu.draw` for P21 too). No real HDR content with a reference was available; the highlight evidence is the synthetic levels probe.
- **P22 cycle state:** acceptance rule revised (CLAUDE.md). C-line reopened: c4m22 (game dev sets −0.13 to −0.70% LPIPS, temporal still / moving better) **failed its pre-registered held-out run on criterion 4** (overshoot growth at equal Strength +0.04 to +0.08 codes on qrisp_test / splat_test; game LPIPS −0.30%, splat DISTS +0.6 to +1.3%); not promoted. c4s22, c4m25, c4ma rejected at screening. Record: [P22_RESEARCH.md](P22_RESEARCH.md). MV history re-read and MV2 variants: same frontier as the shipped history (not pursued). W28 edge-asymmetric apply: modest synthetic gain, parked. T12 frame-rate normalisation: removes W29's equal-Strength intensity drift at no measured cost (P22 component candidate). Fresh held-out set built (`fresh_data.py`: qrisp_fresh 54, gameir_fresh 64 tiles, plus fh6_test). Next: re-check D7 and peak support on today's defaults, then T12 Tier 2.
- Earlier H14 (PQ-shaped tail) gave the same quality at +56 to +100% scRGB cost; H12 / H12k / H13 traded one luminance range for another.

## P21 shipped (2026-12-10): supported-peak ceiling

**Production `Acuity.fx` = P21, SHA-256 `0e63520283130beffd2ab4e5d6e450ad4532e7f5549e78d2f498fd6a3400945a`** (= `bench/baselines/AcuityP21.fx` = `bench/experimental/AcuityP21c.fx`). Record: [P21_RESEARCH.md](P21_RESEARCH.md) ("P21 cycle 2", "P21 production candidate"). Research shader with every switch: `bench/experimental/AcuityP21x.fx` (defaults = P20).
- **L1, supported-peak ceiling (HQ, `ACUITY_PEAK_CEILING` default 1):** the thin-peak allowance is capped at h0(√(2π)σ − 1), σ from the pixel's own 1 px / 2 px profile across the peak (METHOD.md). Thin probe: impulse amplification S 1.6–2.4 1.032–1.039 → 1.026–1.030, line RMSE and grain gain unchanged. 8 sets at matched g_mid (`claude_p21_sets_pm.json`): detail RMSE lower on 8/8, out-of-range excess ≤ P20 on 8/8 (BSDS −0.9 / −1.0%), LPIPS BSDS −0.08 / −0.20%, others within ±0.03%. HUD equal (`claude_p21_hud_pm.json`), temporal default still / moving within ±0.05% LPIPS and amplification (`claude_p21_temporal_*_pm.json`), HDR10 / HLG / scRGB LPIPS within ±0.00006 (`claude_p21_hdr_pm.json`). **The gain is small and selective (impulses vs lines); perceptual metrics barely move.**
- **E1, tangent-detail skip:** same output; fewer fetches at Strength ≤ 1.2.
- **Verification:** `_p21_parity.py` HQ vs evidence variant ≤ 4.4e-6, compute / temporal 0, Fast / Lite = P20 at 0, `ACUITY_PEAK_CEILING=0` = P20 at 0 on every path; `candidate_gpu` (TANGENT=0 copy) 245/245 with the mirror now carrying `PEAK_CEILING` and P20's `GROWTH_RULE` (`claude_p21_gpu_validation.json`); compiles 4116 / 0 errors / 0 diagnostics; D3DCompile 1372 / 0 warnings; RGA no scratch, HQ pixel COST 580 → 604 (perf), temporal CS 354 → 394 (`claude_rti_p21.json`).
- **Cost (RTX 5070, SDR, normal mode):** default temporal path 1080p sharp / soft 0.199 / 0.226 → 0.202 / 0.229 ms, 4K 0.834 / 0.930 → 0.834 / 0.936 ms (`claude_p21_time.json`); Performance Mode temporal 1080p 0.177 → 0.180 ms, 4K sharp / soft 0.760 / 0.786 → 0.767 / 0.799 ms (`claude_p21_time_perf.json`); pixel path +1 to +3% (`claude_timing_p21.json`); Fast and Lite unchanged.
- **Not shipped (cycle 2):** coherence-aware confidence C4 and variants (W30: gains with overshoot / grain gain), quantile-calibrated D1 estimator (C1: BSDS +1.5 to +2.4% LPIPS), fitted diagonal weights (C3), FPS-consistent growth (T7: +1.2 to +2.3% LPIPS at 240 fps), LK motion signature (T8: still amplification +1.4 to +10.8%), half ceiling pm50 (QRISP DISTS, thinnest lines). W29 (FPS bias) and W30 open; W31 (impulses) reduced.
- **After promotion (P21_RESEARCH.md):** C2 staircase cue rejected at screening (separates only unfiltered aliasing); E2 workgroup 8 / 32 slower than 16 (4K temporal +47% / +16%); L3 2 px-support margin bound rejected (BSDS LPIPS +1.2 to +2.2%). Temporal default validated under variable frame time (8.3–25 ms: as its mean) and frame generation after ReShade (still amplification −10 to −18%, LPIPS −0.03 to −0.78% vs spatial, bias +7.1%); P21 = P20 T within ±0.03%. K1 joint (hue-preserving, luma-neutral) chroma limit rejected: colour error ±0.9%, SRGD LPIPS +0.12 to +0.26%. K2 (HDR chroma + joint limit) rejected: colour error still +1.6 to +3.5% on gameir (W28). T10 per-pixel history state (still counter / direction run in spare f16 bits) for the confidence stretch rejected: best point still LPIPS −0.62% for +40–50% pan trails. S2/N2: new weakness W32 (noise on smooth ramps / defocus is sharpened; gradient-based grain support). Curvature support gains on grainy photos, splat, SRGD but costs +0.3 to +1.7% LPIPS on clean game frames; not adopted. G3 corners/junctions probe: no defect (tangent terms inactive there; corners lag edges only by the limiter). H11 HDR levels 0.05–2000 nits: valid in all spaces, halos ≤ 1.1% of the step; scRGB highlights restore least; H12/H12k (PQ or higher-knee scRGB curve) rejected (gameir +0.9 to +1.4% LPIPS). R1 32 px regional cells (corrected run R1b; first run lacked the band term): game sets dev +5.2%, QRISP +0.9 to +1.9% LPIPS, photos −4.5%; rejected. M1 per-pixel band blend: w × confidence gains photos −23%, splat −15%, dev −4.7% but costs QRISP2 +8.4%, GameIR +5.1% (texture vs noise, W32); rejected. T11 noise-aware temporal grain rejection (match tolerance, pull radius, growth gate scaled by the noise floor): dynamic-grain gain 1.95 → 1.57, but pan trails +40 to +160% and still LPIPS +0.4 to +1.4%; rejected. M1q (band routing of low-confidence pixels where the regional noise floor is 1–2 codes): gains on dev sets (splat −2%, dev −0.6 to −1.1%, photos measure-dependent), but the pre-registered held-out run failed (qrisp_test +0.75% LPIPS, no held-out gain); not shipped. MV1 ceiling test (history warped with exact engine motion vectors, mirror): flicker in motion −6 to −13% but last-frame LPIPS +0.3 to +2.0%; motion compensation not worth building. X1 residual-structure grain cue (lag-1 correlation of the Laplacian residual): ramp-noise gain −17% but QRISP2 +0.5%, GameIR +0.16% LPIPS (gentler: −5% / +0.06%); same frontier as N2, rejected. H13 scRGB curve with the shipped low end and a gentler tail: 2000 nits 9.66 → 8.54 PQ RMSE but 50–200 nits 7.30 → 8.27; rejected (bounded range, every curve trades one range for another). W28 mechanism found: the deficit is on the dark side of linear-light-blurred highlight edges (skew under the compressive tail), not the clip bounds; documented domain limit. M2 mode-2 check: intensity across content 3.5× less consistent than mode 1; better at equal Strength (lower intensity on sharp content), worse on 6/8 sets at matched intensity; README wording corrected. E3 occupancy / per-pass: no scratch; only the 1/64-grid cell pass is register-heavy (221 VGPRs) and the statistics passes cost ≤ 0.033 ms at 4K; HQ's extra cost is the gradient pre-pass (fusion rejected in P20).

## P21 research cycle 1 (2026-12-09)

Record: [P21_RESEARCH.md](P21_RESEARCH.md). Research shader `bench/experimental/AcuityP21x.fx` (switches; defaults = P20; compute and temporal exact, pixel path ≤ 6e-7 float). Production `Acuity.fx` unchanged (P20 `c9ff4cc8…`).
- **No promotion:** no candidate gave an overall gain over P20 without a disallowed regression.
- **Line support (S1, best quality candidate):** recovers thin lines under grain without impulse gain; LPIPS −1.6 to −2.6% on splat_dev, smaller gains on bsds_val / dev / srgd_test; but gameir_train +0.12 to +0.19% LPIPS and overshoot vs reference +0.1 to +2.6% (line centres restored past the reference). Not shipped (owner delegated the call): gains are outside the game domain (neutral on fh6 / qrisp, worse on gameir) and the overshoot rule is broken.
- **Orientation-selective confidence (D2–D6):** D2 improved every game / real-time set (also through the temporal default, still and moving) but amplifies impulses and grain and raises overshoot on 5 of 7 sets; margin and orientation-weighted forms lose the gain; D7 (impulse-guarded) keeps impulses at P20 but still raises grain gain and overshoot, with game gains (≤ 0.23% LPIPS) below the photo / splat losses (≤ 0.51%). Rejected.
- **Temporal:** P20's growth rule raises equal-Strength still intensity +4.3 to +5.0% (A1, documented). Confidence-targeted stabilisation lowers still shimmer and LPIPS but raises pan / disocclusion trails +15 to +200%; not adopted.
- **Efficiency:** `X_TDSKIP` (skip tangent-detail fetches below the Strength ramp) bit-exact, 0.2–5.4% faster; held for the next quality release.
- **Frame rate (30–240 fps, real still segments):** stabilisation works at every rate; equal-Strength bias +2.8% (30 fps) to +9.9% (240 fps), new W29, no fix adopted.
- **Shock step / FP16 (G1, G2):** removing the shock step moves LPIPS ≤ 0.6% on 2 of 5 sets in opposite directions (helps fh6, controls overshoot), so a curvature-confidence refinement has no measurable headroom; FP16 coherence / flag packing error ≤ 0.0014 (no defect).
- **Not reached:** HDR validation of new terms (none shipped), Lite / workgroup studies (speed only).

## P20 shipped (2026-12-08): temporal stabilization by default

**Production `Acuity.fx` = P20, SHA-256 `c9ff4cc86da31e99563f1e77f1b893d9eb929104fbb555723f690bc610f75349`** (= `bench/baselines/AcuityP20.fx`). Record: [P20_RESEARCH.md](P20_RESEARCH.md). Research shader with every tested switch: `bench/experimental/AcuityP20x.fx` (defaults = P19).
- **Growing-correction rule (H1):** history weight 0 when the history has the correction's sign and a smaller magnitude. P19 T's +1% still-segment LPIPS was history lag after camera stops (TAAU keeps converging ~15 frames; correction 0.87× spatial). QRISP still segments vs P19 spatial at g_mid 1.10 / 1.15 / 1.25: amplification −8.4 / −11.8 / −14.9%, LPIPS +0.18 / +0.06 / −0.10%, DISTS +0.01 / −0.21 / −0.47% (P19 T: −11.4 / −15.7 / −19.3%, +1.06 / +1.17 / +1.01%); moving 12 segments amplification −0.5 to −0.8%, LPIPS +0.06 to +0.08% (P19 T equal); ghost trails (FH6 / Dawnwalker) mean −32 to −47% vs P19 T, cut identical; ColorVideoVDP / CGVQM within ±0.003 JOD / ±0.3 (`claude_p20_temporal_*`, `claude_p20_ghost.json`, `claude_p20_video_still2.json`). Stability default stays 0.65 (1.0: 2 points more still reduction, slightly worse moving LPIPS).
- **`ACUITY_TEMPORAL` default 1** (W27): D3D9/10 and Lite stay spatial; `ACUITY_TEMPORAL=0` = P19's default output exactly.
- **3 px apron (H9):** temporal tile 22×22; bit-exact; timing (`claude_p20_time.json`, `_perf.json`, interleaved, P19 same run): temporal −2.3 to −7.7% normal mode, −0.7 to +1.5% Performance Mode; pixel / compute within ±0.5% (one +1.2% outlier). Default path cost vs P19 default: 1080p 0.158 → 0.187 ms, 4K 0.694 → 0.834 ms (normal); 0.153 → 0.167, 0.699 → 0.759 ms (Performance Mode).
- **Verification:** GPU parity (`_p20_parity.py`): pixel path spaces 1–4 = P19 at 0 codes; compute and temporal = the evidence variant at 0 codes. Consistency (`claude_p20_consistency.json`, `_blur.json`): compute vs pixel and Stability 0 vs compute equal to P19's own in every colour space. `ACUITY_TANGENT=0` = P16 on pixel and compute (0 codes). Compiles 4116 / 0 errors (`claude_compile.json`), D3DCompile 1372 / 0 warnings (`claude_warning_check.json`), D3D9 slots unchanged (730 / 731). RGA (`claude_rti_p20.json`): temporal CS cost 374 → 354 (perf) / 435 → 415 (normal), VMEM 17 → 9 / 20 → 12, VGPRs 54 → 55 / 60, no scratch.
- **Equal-shimmer reading (H11, re-analysis):** at the same still-camera amplification P20's default allows 40–50% more Strength, giving LPIPS −7.3 / −8.1 / −8.6% and DISTS −3.9 to −5.4% vs P19 on the 3 still segments (spread −0.2 to −21%); moving −0.2%. Default Strength unchanged.
- **H17 edge shimmer:** on high-contrast edges only, P20 vs P19 still amplification −8.3 / −11.5 / −13.2% (g 1.10 / 1.15 / 1.25), as on whole frames (`claude_p20_summary_still_edges.json`).
- **Rejected after measurement:** HDR chroma (H7, W28), Stability 1.0 (H1b), tile-matched history (H3), pre-pass fusion (H8), crossing-texture narrowing (H4), temporal HUD cue (H10), softness-gated SPg limiter growth (H12: overshoot vs reference +1 to +4.7%, gains only on dev photographs), edge-line-gated tangent detail (H13: Kodak mild blur −1.3 to −1.7% LPIPS, Lanczos Urban100 +1.5 to +7.5%), near-Nyquist residue cue (H14: splat and GameIR content reads like Gaussian blur), 1 px tangent-detail reach (H15: Lanczos Urban100 +1.5 / +3.6%). Lite: no new candidate (prior limit H25).
- **Limits:** P20's improvement is temporal (still-camera shimmer, history lag, trails); single-frame quality equals P19. Moving-camera stabilization stays ~−1% (W24). Video metrics do not separate the series.
- Tools: `_rti_baseline.py` configurations now set `ACUITY_TEMPORAL` explicitly (P20 changed the default). New scripts `_p20_*.py`.

## P18 shipped (2026-12-07)

**Production `Acuity.fx` = P18, SHA-256 `a56e23087ce5ec388149dcebfc8f773458e0e14ad992d3713f1b678cfb2fdfd4`** (= `bench/baselines/AcuityP18.fx`). P17's edge-directed terms now also run with `ACUITY_COMPUTE=1` / `ACUITY_TEMPORAL=1`; the history match adds the 2 px cross; the previous history is read through a shared tile. Record and decision: [P18_RESEARCH.md](P18_RESEARCH.md).
- Criteria 1–3 (`claude_p18prod_consistency.json`): pixel path = P17 at 0 codes; compute vs pixel max 0.030–0.062 codes (P16's own 0.031–0.062); Stability 0 = compute; `ACUITY_TANGENT=0` = P16 on compute and temporal at 0 codes.
- Criterion 4 (`claude_p18_temporal_summary.json`, 3 still + 12 moving QRISP segments): amplification −2.8 to −4.8% vs P17 spatial, LPIPS +0.35 to +0.39% vs P17 spatial and −0.22 to −0.34% vs P17 temporal. Video metrics (still only) ≥ P17 temporal 6/6.
- Criterion 5 (`claude_p18_ghost_w.json`): disocclusion trail −29 to −53% vs P17 temporal (P18a without the 2 px match: +15 to +45%).
- Criteria 6, 7 (`claude_p18prod_correct.json`): colour flicker at P17 spatial's level; sizes / colour spaces / Strength 0 / NaN-Inf all pass; compiles 4116 / 0 errors, D3DCompile 1372 / 0 warnings (`claude_compile_p18prod.json`, `claude_warnings_p18prod.json`); RGA 72 / 0 errors (`claude_rti_p18.json`).
- Criterion 8 (`claude_timing_p18.json`): temporal 0.177 / 0.334 / 0.795 ms at 1080p / 1440p / 4K, within the additive bound except 1440p (+0.018 ms). Performance Mode not timed.
- Harness: `bench/gpu/gpurun_p18.exe` (pre-pass on the compute path, `GPURUN_HISTORY_SLOT`, `GPURUN_LINEAR_INPUT_SLOT`); `gpurun.exe` unchanged. P18 scripts: `_p18_*.py`, `_time_p18.py`.
- Competitor benchmark of P17 (owner request): spatial done on 12 sets (`claude_cmp_summary.json`, `_cmp_summary.py`); temporal line done in P19 (`claude_v2_temporal_cmp.json`, plus the static-camera read `claude_p19_cmp_still.json`): Acuity's spatial path adds more still-camera shimmer than LumaSharpen / AdaptiveSharpen at matched mid-band gain (1.41–1.60× vs 1.17–1.47×); the temporal mode brings it to 1.22× (WEAKNESSES W27; P19_RESEARCH "Competitor temporal line").

## P19 shipped (2026-12-08): limitations review of P18, three corrections

**Production `Acuity.fx` = P19, SHA-256 `d63eb0ced6b6c771780afbfdcd8a42176931c162161f8f3370a6c2c1eeba2d75`** (= `bench/baselines/AcuityP19.fx`). P18 plus three corrections; every other P18 behaviour unchanged. Record: [P19_RESEARCH.md](P19_RESEARCH.md).
- **scRGB apply (pre-dated P16):** the luma change is a luminance gain capped at 2× (rest added equally) instead of an equal shift of R, G, B, which pushed saturated colours below 0 (0.24–0.35% of pixels, |Δu′v′| p99.9 0.07–0.13 on real frames). Now chromaticity is kept (|Δu′v′| ~1e-8), luminance result identical. Affects scRGB in every tier and path, so scRGB is no longer bit-exact with P16–P18.
- **Chroma term grain support:** the SDR chroma term now gets the luma term's support edge² / (edge² + threshold²) (Grain protection raised to the regional noise floor). Colour-noise gain with Grain protection 0.5: 1.13 → 1.01; at default Grain protection 0 the output is within 0.004 codes of P18 on real frames.
- **History match (temporal):** also tests the 1 px diagonals and the 3 px cross (P18: centre, 1 px and 2 px crosses), which the correction reads. Sparse moving sparkles over real frames left the previous correction in place at those offsets (p99 2.4–6.3 codes; the 3 px class a P18 regression from the tangent band); now p99 0.00, and synthetic trails −25 to −93%. QRISP: still-scene amplification vs P17 −11.4 / −15.7 / −19.3% (P18 −12.0 / −16.6 / −20.6%), LPIPS better (+1.06 / +1.17 / +1.02% vs P17; P18 +1.25 / +1.41 / +1.33%), moving equal (`claude_p19_blind*.json`, `claude_p19final_temporal_summary.json`; all 60 moving segments vs P18: amplification +0.06 to +0.12%, colour amplification −0.2 to −0.3%, LPIPS −0.03%, `claude_p19_moving60_summary.json`). Verified: compiles 4116 / 0, warnings 1372 / 0, compute path without history 36/36 identical, consistency as before except Stability 0 vs compute max 0.004 codes (float reordering); mirror parity identical to the intermediate file (`claude_p19final_gpu_validation_t0.json` 260/260, `claude_p19final_parity_p17j.json` 240/240); fp16 static temporal vs compute ≤ 0.002 codes; noise-floor change leaves ≤ 0.1 code mean lag (`claude_p19_final_checks.json`).
- Rejected after measurement (no change): rejection on the correction's inputs (orientation, coherence, shock curvature, confidence, softness, exposure), temporal colour flicker, fp16 precision, chroma luma leakage, shock-side flips, combined bounds, intermediate storage / bandwidth (an 8-bit pre-pass would save ≤ 1.7%). Reprojection oracle: perfect engine vectors would give −8 to −12% amplification on moving segments (now −1%) at LPIPS +2.5%. Kept as documented limits: no reprojection (W24), weak crossing texture at Strength > 1.2 (W25).
- Verification: SDR real frames vs P18 max 0.0038 codes (HQ adaptive only; all other tiers, modes, debug views 0) (`claude_equiv_p19_vs_p18.json`); `ACUITY_TANGENT=0` vs P16 SDR 15/15 at 0 codes (`claude_equiv_p19t0_vs_p16.json`); path consistency as P18 (`claude_p19prod_consistency.json`); `candidate_gpu` parity on the `ACUITY_TANGENT=0` copy 245 cases pass, scRGB max 0.020 (`claude_p19_gpu_validation_t0.json`); `_p17j_parity` 47/240 over = P18's float-order outliers (one scRGB case swapped) (`claude_p19_parity_p17j.json`); soft-tile chroma parity 0/24 over (`claude_p19_soft_parity.json`); compiles 4116 / 0 errors, D3DCompile 1372 / 0 warnings; RGA no scratch, HQ pixel cost 559 → 580, apply pass 197 → 219, +3 VGPRs (`claude_rti_p19.json`).
- Timing (RTX 5070, `claude_timing_p19final.json`, `_perf.json`, P18 in the same run): normal mode pixel and compute within ±1% of P18; temporal 0.187 / 0.359 / 0.838 ms at 1080p / 1440p / 4K (P18 0.174 / 0.330 / 0.787, +7.4 / +8.7 / +6.5%, the history match). Performance Mode: temporal equal to P18 (0.158 / 0.289 / 0.731); 4K pixel +1.6 to +4.2% over four runs (the chroma support arithmetic, 0.024 ms; isolated with `ext/p19work/AcuityP19v_*` variants, no cheaper form).
- Mirrors: `candidate_ref.SCRGB_GAIN` (True; False = P18 and earlier), `p17_sets.chroma_term(…, threshold2)`; `_p17j_parity.py` mirrors the support. New scripts: `_p19.py`, `_p19_synth.py`, `_p19_spatial.py`, `_p19_soft_parity.py`, `_p19_blind.py`, `_p19_reproj.py`, `_p19_cmp_still.py`, `_p19_equiv.py`. Research shader `bench/experimental/AcuityP19x.fx` keeps every tested variant (`X_*` switches).

## P17 shipped (2026-12-03 decision, productionized 2026-12-07)

**Production `Acuity.fx` = P17, SHA-256 `622da3e99574e17e1c6001626fd6fe59d4ee28e87c3bb67652bbfea5e1be3416`.** It is the experimental P17j (`bench/experimental/AcuityP17j.fx` `e965c812…`, = CB j5) with the research switches fixed and their dead branches removed (tensor pass, compute pre-pass, LOCAL 0/1, EXACT, REUSE, `ACUITY_LIMIT_GROW`). One user switch: `ACUITY_TANGENT` (default 1; 0 = P16 HQ bit-exact). Decision and evidence: P17_RESEARCH.md "P17 decision" (lines 1–6 pass, line 7 cost fails and is overridden on the totality of evidence, with disclosed limits: small gain, selection on development sets, partial fresh-data transfer, SDR-only chroma, HQ pixel path only).

Verification of the production file:
- GPU equivalence vs P17j: 15 cases (every tier × A0/1/2, compute, debug views, S4, S0, preset 3), all 0.000000 codes (`claude_equiv_p17_vs_p17j.json`).
- `ACUITY_TANGENT=0` vs P16: the same 15 cases, all 0.000000 codes (`claude_equiv_p17t0_vs_p16.json`).
- Mirror parity (`_p17j_parity.py`, 240 cases): 47 over the allowance, identical to P17j (float-order shock-side and tangent flips; max by colour space 0.04–0.10 codes); negative control fails 72/72 (`claude_p17_parity.json`).
- Compiles 4020 / 0 errors (`claude_compile_p17.json`); D3DCompile 1324 / 0 warnings (`claude_warnings_p17.json`).
- Timing, RTX 5070, normal mode (`claude_timing_p17.json`): HQ default 1080p 0.158 vs P16 0.078 ms (+104%), 1440p 0.288 vs 0.134 (+115%), 4K 0.725 vs 0.301 (+141%). HQ fixed, Fast, Lite within noise (−0.2 to +0.7%; one 4K HQ-fixed sample +2.7% with identical code). Performance Mode (`claude_timing_p17_perf.json`): HQ default 1080p 0.146 vs 0.068 ms (+114%), 1440p 0.280 vs 0.133 (+111%), 4K 0.654 vs 0.275 (+138%); other tiers identical code, spread −6.7 to +3.6% (run concurrent with the CPU-bound RGA sweep).
- Tool changes: `compile_matrix.py` / `warning_check.py` detect the tensor-pass-free build from the source (no `AcuityTensorPS`).

Next: the owner-requested competitor benchmark (set `cmp` now includes the native P17 series `P17 HQ S…`), then the open items in WEAKNESSES W21.

## P17 sharpening-quality research cycle (2026-12-02): P16 retained at the time (superseded: P17 shipped, above)

Full record: [P17_RESEARCH.md](P17_RESEARCH.md). **At the time the production shader was unchanged (P16 `210713ee…`); P17 has since shipped.**

**Goal reset (2026-12-03 evening):** holistic promotion under evaluation framework v2 (P17_RESEARCH.md "Goal reset … framework v2": LPIPS + DISTS at default and strong points on 12 sets, artefacts, detail, temporal amplification on QRISP TAAU sequences, rule-chosen visual crops, shader pipeline). Fresh footage is not required; the owner-capture loader (`bench/owner_capture_data.py`) stays available but no captures are expected. Motion-vector add-on route ruled out by the owner (M3 cancelled, no result).

**Current state (v2):** CB j passes lines 1–5 (small gains: about −0.9% LPIPS / −1.9% DISTS pooled at the default, −1.8% / −4.2% strong; temporal tie at default, −2.6% strong); lines 6 (visual) and 7 (shader) pending. New weakness found: P16 raises TAAU frame-to-frame error by ~35% (default) / ~78% (strong), two-thirds of it on the 10% highest-contrast pixels. TQ (uniform smoothing) rejected; ATQ (contrast-adaptive) running.

**Owner request (2026-12-03), run once P17 is finished:** benchmark the final P17 shader against ReShade CAS, LumaSharpen and AdaptiveSharpen (pinned upstream shaders, native D3D11) at matched intensity on the 12 sets (LPIPS, DISTS, overshoot, detail) plus the temporal line. Set `cmp` in `bench/v2_sets.py` (P16 + competitor grids, smoke-tested); add the P17 series, run `_ng_eval` (`NG_DISTS=1 NG_CHUNK=4`) and `_v2_temporal.py`.

Mirror and prototypes:
- Mirror `bench/candidate_ref.py` is now `b9e0023c…`. It gains the research toggles `LIMIT_SP` and `LIMIT_R5`, both default off, so shipping output is unchanged.
- Prototypes are in `bench/p17_sets.py` (`18b43645…` when the criteria were registered; later sets D7–D9 added after the regression run) and `bench/_p17_*.py`.

**Measured and rejected:**
- Oracle spatial allocation is worth 2–6% LPIPS, but it cannot be predicted from the input: ridge, MLP and an end-to-end LPIPS-trained allocator all fail (W20 extended).
- A 5×5 limiter range (= H16).
- A limiter allowance that scales with Strength (edge halos 4–23%).
- A noise-gated directional normal band (= B1n).

**Frozen candidate P17c**, two parts:
- **D:** the band term averaged ±3 px along the structure-tensor tangent, blended by coherence².
- **SPg:** above S0.8 the limiter allowance grows with Strength only where the peak gate is open, so edges are unchanged.

Selected on CGVQD val: −2.8 / −4.2 / −9.3% LPIPS at g_mid 1.15 / 1.25 / 1.35.

**Regression suites, run once after the criteria were written** (`claude_p17_verdict.json`):
- Real renders: −1.9 / −4.7% (g_mid 1.15 / 1.25) and −2.2 / −3.2% (g_grad); worst family +1.0%.
- Synthetic (indep): −1.4 to −6.6%.
- Temporal shimmer and noise gain are lower at matched intensity. Edge overshoot and halo are identical to P16. Thin-line recovery is higher.
- **Failed:** overshoot outside the 3×3 range is +8.0% at g_mid 1.25 (limit +5%; from SPg).
- **Worse:** the worst-pixel HUD change is 7–23% higher (from D).

**Outcome: Equivalent / Inconclusive; not promoted.**

Post hoc, D alone (**P17d** = `ACUITY_LIMIT_GROW=0`) passes criteria 1–3. Later dev/val work (after the regression run, so no validated superiority):
- **D7** caps the smoothed band term at 1.25× the pixel's own (worst-pixel HUD change within +1–3% of P16).
- **D8 soft** also smooths the pixel-scale detail term along the tangent (taps ±2 px, weight 0.2, coherence⁴).
- **D10** builds the tensor from 3×3 gradients in the main pass, removing the tensor pre-pass.

**P17f** (= D7 + D8 soft + D10; `AcuityP17c.fx` with `ACUITY_LIMIT_GROW=0`, `ACUITY_TANGENT_CAP=125`, `ACUITY_TANGENT_DETAIL=1`, `ACUITY_TANGENT_LOCAL=1`) is the recommended candidate for the fresh-data validation (W13):
- dev/val real renders −2.4% / −4.1% LPIPS vs P16 at g_mid 1.15 / 1.25, worst family +0.8%, lower detail RMSE and g_hf, no oor increase;
- splats −3 to −8%; BSDS sharp −9 to −13%; synthetic blur / upscale +2 to +5%;
- no measured artefact regression (HUD, probes, FH6 temporal);
- HQ default 4K 0.63 ms vs 0.27 ms (+130%), 1080p +93%; the equivalent packed build **P17g** (`ACUITY_TANGENT_LOCAL=2`) is 0.58 ms (+112%), 1080p +84%.
- held-out `splat_test` (Dock, never used for selection; pre-registered): consistent, −1.5% / −3.3% mean LPIPS vs P16 at g_mid 1.15 / 1.25, every level better (one domain only).
- **pre-registered regression-suite run (once):** criteria 1–3 pass (real renders −2.76% / −5.31% mean LPIPS at g_mid 1.15 / 1.25, worst family +0.97%, oor −0.1% / −6.0%, synthetic mean −1.7% / −3.8%), criterion 4 fails on the HUD worst-pixel change only (+3–6% vs P16; rms and p99 lower) → **Equivalent / Inconclusive** under the rules, not promoted (`claude_p17f_verdict.json`).
- **SRGD fresh-data check (pre-registered, once):** not supported. Mean LPIPS +2.25% / +0.86% vs P16 at g_mid 1.15 / 1.25 on UE spatial-upscale renders; 3 of 4 scenes worse than +1.5%.
Details and tables: P17_RESEARCH.md, "D9–D10" and "SRGD".

**Experimental shader** `bench/experimental/AcuityP17c.fx` `de120f1e…` (ec122077… original P17c; the D7, D8, D10, REUSE, DETAIL_FADE and TANGENT_CS defines are opt-in, default output unchanged, parity identical) (P17a = SPg only: `AcuityP17a.fx` `4cf914b4…`; HQ pixel path; full-res RGBA16F pre-passes):
- **Parity:** P17c 206/216 (exact-interpolation build 212/216); P17d + cap 212/216; P17e 211/216; P17f 193/216, P17g 196/216 (isolated float-order-sensitive pixels, max 0.23 SDR code; documented).
- **Compiles:** P17c and P17e 4116 / 0 errors, D3DCompile 1340 / 0 warnings; P17f and P17g 4020 / 0, 1324 / 0.
- **Timing (RTX 5070), HQ default 4K:** P16 0.27 ms, P17c 0.79 (+171%), P17d + cap 0.78, P17e 0.86, P17f 0.63 (+130%), P17g 0.58 (+112%). Most of the cost is the full-res pre-pass (memory traffic); the main pass also recomputes the band term the pre-pass already holds. Fast and Lite are within ±1.5% of P16 (P17d builds).
- **RGA (P17d + cap):** HQ main PS COST 468 vs 397 (VMEM 35 vs 26), plus the pre-pass shaders; other tiers identical to P16.
- **Harness:** `gpurun` gained optional full-res passes (`GPURUN_FULLRES*`; `GPURUN_FULLRES_CS` runs them as compute shaders, `gpurun.exe` `8d902364…`). `compile_matrix.py` and `warning_check.py` take an optional variant path and run in parallel (output identical to serial). `_rti_baseline.py` caches RGA runs by generated SPIR-V and runs in parallel and resumably (tiers and rules in CLAUDE.md).

**SweetOpt on P16:** 12 of 13 suggested regions rejected (narrowed input ranges or not bit-exact). The bit-exact S368 rewrite is not measurably faster and is parked in `bench/experimental/AcuityS368.fx`.

## NG research cycle (2026-12-02): P15 retained

Full record: [NG_RESEARCH.md](NG_RESEARCH.md). P15 is frozen in `bench/baselines/AcuityP15.fx` (`5f78aa30…`) with mirror `bench/baselines/candidate_ref_p15.py` (`3988e339…`). The production shader is unchanged. The mirror `bench/candidate_ref.py` (now `d538cfb3…`) gained one research toggle, `BAND_HP` (default None, shipping output unchanged); NG1 experimental shader `bench/experimental/AcuityNG1.fx` `7b5dc9a9…`.

- **Information limit (W20):** on real renders the MSE-optimal linear restoration is ≤ 1 at every frequency (input/reference coherence 0.48 at 0.26 c/px, 0.07 near Nyquist). Hashed least-squares kernels never sharpen. Regularized deconvolution (direction C) only helps synthetic linear blur.
- **H26 multiscale band-pass:** band-pass kernels (target-fitted 5×5/7×7, DoG) in the band slot give a workload trade-off. **Equivalent.**
- **H27 directional (structure tensor):** FH6 FSR gains hold under both intensity matchings. It fails the pre-registered criteria narrowly (ALSARR, g_grad). **Specialized/promising**; needs fresh FSR/DLSS data.
- **NG1 (LPIPS-trained 5×5 band kernel, same taps):**
  - At matched mid-band gain, held-out real renders improve by 2.7–6.6% LPIPS, with lower detail error, g_hf and overshoot. On dev it also shows lower noise gain, HUD change and temporal shimmer.
  - At matched gradient energy it only improves by 0.4–0.6%, with DLSS +2.2% and ALSARR +1.9%, and synthetic TAA is +16–17%.
  - **Equivalent (frequency-balance trade-off), not promoted.** Experimental shader `bench/experimental/AcuityNG1.fx`.
- **Remaining data limit:** every real-render set with a reference has now been used for evaluation. Any further promotion needs a fresh capture set (W13).
- **Compute-path timing (W19): fixed in P16** (below). The compute/temporal regression since P11 is recovered, and the PS path is unchanged.

## Shipping shader state

- `E:\sharpening\Acuity\Acuity.fx` SHA-256 **`622da3e99574e17e1c6001626fd6fe59d4ee28e87c3bb67652bbfea5e1be3416`**. **"P17"**: see "P17 shipped" at the top. P16 is frozen in `bench/baselines/AcuityP16.fx` (mirror `bench/baselines/candidate_ref_p16.py`).
- Previous: `E:\sharpening\Acuity\Acuity.fx` SHA-256 **`210713eebad5f248d9534172c3201c034a41dce117907f753a5e5aa7fc2a5d60`**. **"P16"** = P15 with two bit-exact compute-path changes (W19): it restores `saturate` on the shared-memory tile load (identity on UNORM buffers, skipped for scRGB), and it computes the history store's debug value under a uniform `[branch]`. Mirror unchanged (`candidate_ref.py` `d538cfb3…`, output identical to `3988e339…`).
  - GPU equivalence vs P15: 51 cases at 0.000000 codes (`claude_equiv_p16_vs_p15.json`; `_compute.json` = 36 compute cases, HQ/Fast × A0–2 × debug 0–5).
  - Compiles: 3924 / 0 errors (`claude_compile.json`); D3DCompile 1308 / 0 warnings.
  - RGA (RDNA3, perf mode): PS paths identical; CS COST 251 → 254 at 47 VGPRs (`claude_rti_csab.json`).
  - RTX 5070, two independent interleaved runs, all 8 cells faster in both (`claude_timing_cs_w19.json`, `_rep.json`): HQ compute 4K 0.377 → 0.363/0.365 ms (P11 0.364), HQ temporal −1.3/−1.5%, Fast compute −1.9/−2.3%, 1080p HQ compute −4.2/−4.3%.
  - Experimental bisect copies: `bench/experimental/AcuityCSa.fx` (saturate only, −1.0 to −3.6%), `AcuityCSb.fx` (branch only, −0.3 to −1.4%).
  - P15 frozen at `bench/baselines/AcuityP15.fx`.
- Previous: P15 `5f78aa3076dd6b7860dd9e1fb2b3b1b89ee5a0603e61b3e5a558d0b70751d583`. **"P15"** = P14 + opt-in `ACUITY_LITE_FAST_BAND=1` (H25 4-fetch Lite band; default 0, default output bit-exact vs P12/P14, `claude_equiv_p15_vs_p12.json`; define-on parity 48 Lite cases vs the mirror's `LITE_KERNEL` within allowance, negative control fails 15/48, `_fastband_parity.py`, `claude_gpu_validation_fastband.json`; both builds compile 3924 / 0 errors and 1308 D3DCompile / 0 warnings; timing `claude_timing_variants_p15.json`). P14 `b50b4a21…` = P12 + debug views 3 (regional softness gate, saturate(2m − 1)), 4 (regional noise floor, white = 8 codes) and 5 (limiter attenuation 1 − |limited|/|raw|) (W18), in the PS (HQ, Fast, Lite) and the compute history path. (P13 `2a27640a…` had view 3 only, never shipped.) Mirror `candidate_ref.py` `3988e339…` (adds `debug_value`, `LAST_CLIP`, the H25 toggle `LITE_KERNEL`, default None). Parity 240 spatial + 5 two-pass cases within allowance (`claude_gpu_validation_p14.json`; views 4/5 read regional values through hardware bilinear, allowance 1 / 2 codes; measured max 0.13 / 1.2 codes at isolated pixels, mean ≤ 7e-5); compile 3924 / 0 errors, D3DCompile 1308 / 0 warnings; all other output bit-exact vs P12 on real frames (`claude_equiv_p14_vs_p12.json`); timing −2.9 to +0.4% (`claude_timing_variants_p14.json`). P12 baseline `bench/baselines/AcuityP12.fx`.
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

0. **After P21 (2026-12-10), in order:** (1) W30: a limiter that separates C4's edge / flank gain from its overshoot (the gain and excess share pixels; edge-profile-aware ceilings analogous to L1 are the untested direction); (2) W29: frame-rate-consistent temporal acceptance without the still-view LPIPS cost; (3) motion-compensated history only with an explained-shift test that does not raise still shimmer (T8b was neutral on moving segments); (4) Lite / workgroup efficiency (speed only). Fresh real-time data (no owner captures) remains desirable.


0. **SRGD check: done (2026-12-02), not supported.** On UE renders (540p bicubic 2× vs 1080p, 4 scenes, pre-registered, run once), P17f is worse than P16 at g_mid 1.15 / 1.25 (mean LPIPS +2.25 / +0.86%, 3 scenes worse than +1.5%); detail, g_hf and oor are better. P17f's gains are specific to temporal-upscaler output so far; spatial upscaling at moderate intensity is a recorded limit (P17_RESEARCH.md, W13).
0. **P17h is the current candidate (2026-12-02).** P17h = P17g + `ACUITY_TANGENT_DETAIL_FADE=1` (D8 faded out by regional softness m 1.2 → 1.6). On temporal-upscaler output it is identical to P17f. **Held-out SRGD check (pre-registered, run once, 4 unseen scenes):** within ±0.2% LPIPS of P16 in every scene (mean +0.09 / +0.07% at g_mid 1.15 / 1.25), while P17f is +2.6 / +2.5% on the same scenes. The fade generalizes; this is robustness, not superiority. g_grad 1.25 is unreachable in ParticleEffects, so the script flag reads "incomplete" (P17_RESEARCH.md "S cycle"). Open: fresh DLSS/FSR/XeSS captures with native references for the one-time promotion run. Builds are in `bench/ext/p17builds/`.
0. **Owner brief (2026-12-02), P17_RESEARCH.md "Owner brief":**
   - **Data search:** no new public DLSS/FSR/XeSS-vs-native set exists. Exact capture requirements are in [CAPTURE_GUIDE.md](CAPTURE_GUIDE.md); QRISP and Arm are the alternatives, and both need the owner's action.
   - **W16 analysed:** at matched scene g the HUD changes less than under P16 overall (rms −6%, p99 lower, HUD-crop LPIPS −14%). The worst-pixel excess is isolated on glyph curves: 1.8–3.2% of HUD pixels more than 4 codes above P16, 7–9% more than 1 code below. Not a broader artefact.
   - **Cost:** shared-memory compute pre-pass `ACUITY_TANGENT_CS=1` (P17h_cs, same output: max 0.016 codes). HQ default is 0.562 ms vs P17h 0.591 at 4K (P16 0.278); 1440p −4%; 1080p unchanged. About 0.23 of the remaining 0.28 ms extra is the full-resolution pre-pass itself.
   - **Recommendation: P16 stays.** P17h / P17h_cs remains the strongest candidate, but two fresh-data checks (SRGD for P17f, Arm NSS for P17h) have not shown pre-registered superiority; promotion now needs owner-captured DLSS/FSR/XeSS vs native pairs.
   - **X1 (P17h + NG1 kernel) rejected:** better only on NG1's own training/selection data (val XeSS −10.5% vs P17h −4.3%); on BSDS val it repeats NG1's failure (g_grad TAA +14% vs −2%).
   - **Arm Bistro dataset downloaded** (owner-approved, 2.61 GiB, SHA verified; `arm_data.py`). Acuity's own temporal upsampler gives soft output (m 1.1–1.4) unlike real DLSS/FSR, so no sharpener has been run on it. Next: NSS output via `ng-model-gym` (needs owner approval; CAPTURE_GUIDE.md), then a pre-registered one-time P16 vs P17h run. NSS installed and run (owner-approved; `_nss_run.py`, CPU).
   - **Arm NSS fresh-data run (pre-registered, run once): not supported, P16 stays.** Arm's neural temporal upscaler (NSS v1.0.1) on the Arm Bistro scene, domain gate passed (median m 0.92), 22 of 24 tiles. P17h vs P16 relative LPIPS: g_mid 1.15 / 1.25 **+0.84%** / −5.75%, g_grad +0.37 / −4.00% (mean −2.13%, but +0.84% breaks the +0.5% per-target limit). Detail RMSE, g_hf and oor are better at every target. At each method's best Strength the absolute LPIPS ties (0.0655); the gain at g 1.25 lies past both optima, where USM also beats P16 (−9.8%). `claude_p17h_arm_nss{,_verdict}.json`.
   - **Y1 (diagnosis, NSS now development data):** on NSS output P17h's directional band term (D7) is slightly negative (+0.2 to +1.5%) and the tangent-smoothed detail term (D8) carries the high-intensity gain. An in-sample MSE-optimal linear oracle (global and structure-hashed) barely sharpens (g 1.056), lowers detail RMSE by only 3.5% and makes LPIPS worse than the input. Little linear-recoverable detail is left; the LPIPS gain from sharpening there is perceptual contrast. Nothing was tuned on Bistro (`claude_p17y_{s1,oracle}_arm_nss.json`, P17_RESEARCH.md "Y1").
   - **Development cycle on QRISP (QRISP and NSS now development data; owner goal 2026-12-02: no owner captures, promotion on totality of evidence):**
     - D8 causes P17h's DLSS losses. D7 alone is mixed: gains on XeSS, FH6 (FSR 4) and QRISP FSR 1.2; small losses on DLSS 2.2 and NSS.
     - The QRISP MSE oracle blurs: DLSS/FSR output has more mid-band energy than the reference. LPIPS gains there are perceptual contrast, not recovered detail.
     - F2 (band q rising with Strength): selected on QRISP + NSS, but worse on XeSS val (+1.8%) and BSDS val (+2.5%); rejected.
     - Evidence table: `_p17y_evidence.py`. Details in P17_RESEARCH.md, "Development cycle on QRISP".
     - Y3 limiter variants on all 8 evidence sets: SL (5×5 range) and SP (Strength-grown allowance) both trade gains on some sets for losses on others (SP loses on QRISP, splats and SRGD and relies on extra overshoot); rejected.
     - **Cycle conclusion:** no re-allocation of P16's terms (directional, band, limiter) is better on the totality of evidence. P16 retained.
     - Y4/P17j (D7 gated by regional softness, chosen leave-one-set-out): about 0 on the two sets never used to select D7 (QRISP −0.3%, NSS +0.2 to +0.8%), gains only on D7's own selection sets; not promoted.
     - E1 (new class: shock-filter edge-profile step on coherent edges, inside P16): uncapped +1 to +13% worse on every real-render set; capped at 1.25 × |band| about neutral (NSS +0.1 to +0.7%, BSDS up to +1.3%). Fails its pre-registered selection rule; rejected.
     - M1 (multi-frame fusion with input-estimated optical flow, QRISP only): about −1.2% LPIPS at g_mid 1.25, no detail gain, worse at ≤ 1.15 on DLSS. Needs in-shader flow; not taken to Tier 2. With one global translation per frame (the shader-feasible alignment) it is worse: +0.8 to +3.6%. DZ1 (depth-gated strength, Arm Bistro only): the best sign flips between NSS and TAAU output on the same frames; rejected. A1 (matched-artifact read-out of D7/P17j/SL/SP/F2 on all eight sets): no candidate gives more g_mid at P16's overshoot or high-band gain (−2.4 to +3.7%); LPIPS gains at equal artifact track the lower intensity. L1 (learned non-linear band term, two-fold cross-set): worse than P16 on every held-out set (+2 to +17% at g_mid 1.25); rejected. B1 (bilateral prefilter, then P16): worse on all eight sets (+0.4 to +12.6%); rejected. M2: the shipping temporal history is neutral on per-frame quality (±0.05%).
   - **Cycle T/AB/IT (new goal; pre-registered, nine sets): all rejected, P16 stays.** T1 (P16 in another transfer domain): γ 0.75 neutral, toward linear light worse. AB1 (per-pixel band scale from a local blur estimate): gains only on already-sharp content and XeSS val; worse on NSS, FH6 and QRISP. IT1 (P16 cascaded 2–3×): −6 to −8% on NSS, but +3 to +5% on QRISP, splats and SRGD, with faster high-band noise growth. Details in P17_RESEARCH.md. IS1 (per-frame choice P16 vs IT2 from an input statistic, leave one set out): +0.1 to +0.3% mean, splats +3.0%; rejected.
   - **GameIR fresh-data run (pre-registered before download, run once): not supported, P16 stays.** CARLA Town05 mini test SR shard, 720p Lanczos-3 ×2 vs the 1440p render, 2 families, 109 of 144 tiles. Relative LPIPS vs P16 (g_mid 1.15 / 1.25, g_grad 1.15 / 1.25): P17j a −0.1 / −0.2 / −0.2 / −0.3%, D7 local −0.1 / −0.3 / −0.2 / −0.3%, SL r1.0 +0.0%; needed ≤ −1.0% at g_mid. No gain at matched artifact (g_mid within ±0.1%). Details in P17_RESEARCH.md (`claude_p17g_*`).
   - **QRISP fresh-data run (pre-registered before the data existed, run once): not supported, P16 stays.**
     - Data: Qualcomm QRISP test scenes, owner-downloaded; 6 families (3 scenes × DLSS 2.2 / FSR 1.2) against the 2160p-MSAA reference; all 6 pass the gate; 101 of 144 tiles.
     - P17h vs P16 mean relative LPIPS: +0.81 / +0.00% at g_mid 1.15 / 1.25, +0.35 / −0.13% at g_grad.
     - Worse on all three DLSS families (up to +2.8%), slightly better on the FSR 1.2 families. Detail RMSE, g_hf and oor are better.
     - Third fresh-data check without superiority. P17h is retired under the pre-registered rule; P16 remains production (`claude_p17h_qrisp_verdict.json`).
   - **Z1 rejected (dev/val):** P17h without D7 loses most of the gain on XeSS/FH6 dev and val (e.g. FH6 −0.2 to −1.0% vs −1.9 to −4.9%); D7's NSS loss is scene-specific.
   - **X2 (P17h + band-term gain 1.15 / 1.3) rejected:** the HUD worst-pixel excess rises with the gain; the peaks come from the tangent-smoothed band term itself.
   - **IT2e (edge-gated cascade) rejected:** hypothesis falsified on the nine sets. **O2–O4 (oracles):** per-family oracle selection over ten candidate sets is worth only −1.7 to −3.0% mean; best-achievable LPIPS (each method at its own best Strength) favours P17f/P17h on 8–9 of 9 sets (`_p17o_*.py`).
   - **Cycle PS (P17s: D8 weight ramped with Strength; pre-registered):** P17s c selected, fails the advance rule (−0.83% at g_mid 1.15); P17h passes it on the nine sets and was the only promotable candidate for the fresh run.
   - **Fresh validation (pre-registered, run once, 2026-12-03): P17h fails; P16 stays.** QRISP training scenes (3 of 10, owner-downloaded; TAAU from `arm_data` on jittered 540p with measured MV/jitter conventions, 63/108 tiles; `qrisp_train_data.py`) + GameIR mini train shard (4 towns). Union relative LPIPS vs P16 at g_mid 1.15 / 1.25, g_grad 1.15 / 1.25: P17h **+0.87 / +0.40 / +0.46 / −0.26%**, worst family +2.33% (CBApocalypse); P17s c −0.21 / −0.31 / −0.19 / −0.48%, worst +0.07% (info only, gain far below −1.0%). Detail, g_hf and oor pass for both. `claude_p17fr_*`, `_p17fr_criterion.py`; P17_RESEARCH.md "Cycle PS: fresh validation result". With SRGD, NSS, QRISP test, GameIR test and now QRISP/GameIR train, P17-family gains have not transferred to any fresh set.
   - **Cycles LL and CH (2026-12-03, 11 sets incl. the spent QRISP/GameIR train; pre-registered; `_p17_cycle_rule.py`): rejected.** LL (local-Laplacian-style per-tap remap of the band term) trades edge contrast for aliasing suppression: +1 to +4% mean, QRISP −0.4 to −1.1%. CH (chroma detail after P16) −0.1 to −0.3%, artefact-neutral. P17s c on the 11 sets: −0.71 / −1.25 / −0.69 / −1.23%, worst set +0.28%; fails only g_mid 1.15 ≤ −1.0. Gains at light intensity are the binding constraint.
   - **Cycles CB / CB2 / CB3 (2026-12-03; combinations of the light-intensity-safe components; 11 sets, pre-registered each time): none advances.** Frozen leading development candidate **CB j** = D7 (local, cap 1.25) + ½ capped shock step (E1) + D8 soft (softness fade 1.2–1.6, Strength ramp 1.2–2.0) + chroma detail (CH 0.5) gated by regional softness (m 1.0–1.4). Means −0.98 / −1.96 / −0.88 / −1.51% (g_mid / g_grad 1.15 / 1.25), worst set +0.34%, LOSO −1.81%, artefact-neutral; fails only g_mid 1.15 mean ≤ −1.0 (by 0.02). Iteration on these sets stopped to avoid fitting the thresholds. `claude_p17cb{,2,3}_*`.
   - **CB j fresh validation (pre-registered, run once, 2026-12-03): fails; CB j retired, P16 stays.** The other 7 QRISP training scenes (owner-downloaded; same TAAU and convention measurement; no duplicate segments; 3 base-scene groups, 2 / 56 / 61 tiles). Group-mean relative LPIPS vs P16 at g_mid 1.15 / 1.25, g_grad 1.15 / 1.25: **−0.22 / +0.53 / −0.18 / +0.19%** (needed ≤ −1.0 / ≤ −0.5 at 1.25). Better than P16 on all 7 families at light intensity (−0.1 to −0.5%), worse at strong intensity on SunTemple and FloodedGroundsBridges. Artefacts neutral. `claude_p17cbv_*`, `_p17cbv_criterion.py`. All QRISP training scenes are now spent.
0. **P17h (formerly P17f) on fresh data:** capture new DLSS/FSR/XeSS vs native (DLAA/TAA) pairs (Dawnwalker or other titles). Then run P16 vs P17g (`bench/experimental/AcuityP17c.fx` with `ACUITY_LIMIT_GROW=0`, `ACUITY_TANGENT_CAP=125`, `ACUITY_TANGENT_DETAIL=1`, `ACUITY_TANGENT_LOCAL=2`; same algorithm as P17f; mirror set `d10` "local D7+D8 soft") once, under the criteria in P17_RESEARCH.md. Optionally first cut the remaining HQ cost (+112%) with a shared-memory compute version and decide whether +2–5% on synthetic blur/upscale is acceptable.
1. **In-game P11, user judgement:** P11 is installed; measured cutscene pairs are above. Still needed: the user's visual verdict, gameplay frames at the usual 1440p output, foliage shimmer in motion, HUD/text, and whether S4's edge outlines need an algorithmic fix (W8, W10).
2. **Fresh final tests:** BSDS test (3 uses) and the CGVQD test (3 uses) are spent; FH6 test has 1 use (P11). Dawnwalker DLSS/DLAA test has 1 use (P11).
3. **W3 (synthetic TAA/upscale regressions in HQ and Lite):** needs a cue that separates real reconstruction output from linear blur.
4. **W4:** plain USM σ1 edges Acuity on LPIPS on XeSS/FRUC test at matched g, with more overshoot.
5. **W2:** probes done (text crisper, ~2× P8's change near glyphs, no halo; aliasing no worse than P8); in-game HUD check pending.
6. **Repository:** policy in CLAUDE.md/AGENTS.md; run `python tools/repo_audit.py` each milestone. The tracked tree is 124.5 MiB (two Codex frozen files over 10 MiB). `.git` holds 6.0 GiB of unreachable local objects from an earlier reset: reclaimable only by the owner (`git reflog expire` + `git gc --prune`).

## Pitfalls (see ENGINEERING.md)

- **Regional statistics need image-by-image runs.** Native atlases mix tiles. `native_baselines.stack()` handles this; the earlier `claude_val_motion_adaptive.json` is invalid.
- The `.fx` files use LF line endings (Git `text=auto`). Edit them with the Edit or Write tool only.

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
- **P21 (Claude, 2026-12-10):** supported-peak ceiling (blurred-line model) and tangent-detail skip ([P21_RESEARCH.md](P21_RESEARCH.md)).
