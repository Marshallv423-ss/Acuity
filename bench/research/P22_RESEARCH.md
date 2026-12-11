# P22 research record

Started 2026-12-10. Goal (owner): P22 must beat P21 on gameplay restoration overall (selective detail recovery, perceptual
accuracy, temporal stability, real-time cost), judged on the totality of evidence. Baselines: P21
(`bench/baselines/AcuityP21.fx`), P20. Research shader: `bench/experimental/AcuityP21x.fx` (defaults = P20); variants
built with `_p21_variant.py` into `ext/p21work/`.

## Acceptance rule revision (2026-12-10, owner-authorized)

CLAUDE.md / AGENTS.md: "keep halos, overshoot and noise gain at or below current levels" is replaced by a totality-of-
evidence rule (see CLAUDE.md "Acceptance"). Gameplay is the primary domain; photographs and splats test generalization.
No metric is an absolute veto; a regression is weighed by absolute size, visibility, spatial distribution and severity.
Meaningful halos, ringing, ghosting, noise amplification, texture loss, colour errors or impractical cost still reject.
Candidates rejected under the old rule are re-assessed on the new one with fresh runs against P21, and any held-out
criterion is written here before the held-out run.

## Component 1 (in production): scRGB highlight tail (P22a)

H15, `ACUITY_SCRGB_TAIL`; evidence in [P21_RESEARCH.md](P21_RESEARCH.md) "H14 / H15". Snapshot
`bench/experimental/AcuityP22a.fx`. Research variant with the P21 + tail defaults: `ext/p21work/AcuityP21v_p22a.fx`.

## C-line reassessment (C4 coherence-aware confidence)

Under the old rule c4m (P21 cycle 2: LPIPS −0.2 to −0.8% on 6 of 8 sets, DISTS better on most, mean out-of-range
excess +0.004 to +0.026 codes, grain gain on the thin probe up to +0.048) was not adoptable. Re-run on today's defaults
(ceiling, tangent skip, scRGB tail): c4m22 = `X_COHR 10 X_DIAGRATIO 8 X_PEAKMODEL 1 X_PMK 50 X_TDSKIP 1 X_SCLOG 1`;
c4s22 adds `X_COHRSUP 1` (shift gated by grain support).

**Pre-registered held-out criteria (written before any P22 run of these candidates).** Held-out sets: qrisp_test,
gameir_test, dlss_test, srgd_holdout (game / real-time), splat_test (generalization); run once, B vs production at matched
g_mid and matched g_full over the Strength grid of `_p20_sets.py`. A candidate passes only if all hold:
1. Mean LPIPS change over the four game sets ≤ −0.15% at both matched measures, and mean DISTS change ≤ 0.
2. No single game set worse than +0.30% LPIPS at either matched measure.
3. splat_test not worse than +0.50% LPIPS.
4. Mean out-of-range excess: absolute increase ≤ 0.03 8-bit codes on every set.
5. Thin probe (dev-time, not held out): impulse gain not above P21 by more than 0.010; grain-noise standard deviation
   increase ≤ 0.10 8-bit codes at Strength ≤ 2.4.
6. Temporal default (still and moving QRISP segments) at matched intensity: amplification not worse than +1% and LPIPS
   not worse than +0.2%.

**c4m22 vs production, 8 dev sets (`claude_p22_sets_c4m.json`; `_p21_rescore.py`, LPIPS / DISTS % at 25 / 50 / 75% of
the matched range).** Game / real-time: gameir_train g_mid −0.40 / −0.55 / −0.70, DISTS −0.40 to −0.45; qrisp_train
−0.36 / −0.64 / −0.64, DISTS −0.22 to −0.39; qrisp_train2 −0.58 / −0.54 / −0.42, DISTS −0.27 to −0.39; fh6_dev −0.13 /
−0.29 / −0.57, DISTS −0.26 to −1.08; srgd_test −0.14 / −0.23 / −0.29, DISTS −0.32 to −0.36. Same sign at matched g_full,
g_hi and g_grad (qrisp_train2 g_hi −0.28 to +0.03). Generalization: dev +0.22 / +0.14 / −0.32 (DISTS −0.13 to −1.02);
splat_dev +0.03 / −0.06 / −0.61 (DISTS −0.54 to −0.68); bsds_val +0.46 / +0.28 / −0.37 (DISTS +0.20 to +0.66).
Mean out-of-range excess, absolute (8-bit codes, S 1.2 / 1.6 / 2.0): gameir −0.007 / −0.013 / −0.022; qrisp +0.013 /
+0.017 / +0.019; qrisp2 +0.014 / +0.016 / +0.017; fh6 +0.021 / +0.026 / +0.029; srgd ≤ +0.001; dev +0.046 / +0.057 /
+0.064; splat +0.056 / +0.073 / +0.084; bsds +0.046 / +0.053 / +0.054. Game sets meet criterion 4 (≤ 0.03); dev, splat
and photos do not. Thin probe (SDR, same configuration as P21 `claude_p21_thin_c4m.json`): impulse gain ≤ P21's; grain
gain σ 0.7 grain 1.5 S 2.4 1.201 → 1.249 (+0.072 codes of noise std), σ 1.0 1.028 → 1.065 (+0.055): within criterion 5.

**c4s22 vs production (`claude_p22_sets_c4s.json`).** Game sets as c4m22 within 0.04% (gameir g_mid −0.42 / −0.58 / −0.74,
qrisp −0.36 / −0.63 / −0.63, qrisp2 −0.57 / −0.53 / −0.41, fh6 −0.13 / −0.29 / −0.57, srgd −0.14 / −0.22 / −0.27; DISTS
−0.16 to −1.18). Generalization worse than c4m22: splat_dev +0.28 / +0.24 / −0.17 (DISTS −0.16 to −0.23), bsds_val
+0.47 / +0.29 / −0.20 (DISTS +0.44 to +0.81), dev +0.26 / +0.18 / −0.25. Out-of-range growth (codes, S 1.2 / 1.6 / 2.0):
splat +0.028 / +0.033 / +0.033, bsds +0.032 / +0.034 / +0.033, dev +0.040 / +0.048 / +0.054, game sets as c4m22. The
grain gate trades splat / photo overshoot for their perceptual gain; it does not move the game sets.

**Overshoot visibility, c4m22 vs production at Strength 1.6 (`_p22_oorvis.py`, `claude_p22_oorvis_c4m.json`; 16 tiles per
set).** Pixels whose out-of-range excess grows by > 2 / > 4 codes: bsds 0.26 / 0.07%, splat 0.21 / 0.02%, dev 0.17 /
0.04%, qrisp 0.06 / 0.01%, fh6 0.04 / 0.01% (excess shrinks > 2 codes on 0.001–0.14%). Growth p99.9 1.2–3.4 codes;
production's own excess p99.9 23–43 codes. Worst single pixels 16–32 codes. Worst-case crops (`_p22_worstcrop.py`,
`research/p22_crops_c4m/`, 8× nearest): bsds = one isolated pixel in dense aliased stripes, dev = a thin bright line
between dark bars restored slightly brighter along its length; A and B are not distinguishable by eye at 8× in either.
Criterion 4 (mean excess growth ≤ 0.03 codes on every set) is still not met on dev / splat / bsds, so the held-out run is
held back; c4m25 (peak ceiling 25%: most of C4's extra excess on photos / dev sits at peak centres) is screened first.

**c4m25 (ceiling 25%; `claude_p22_sets_c4m25.json`, partial: dev, splat, bsds, qrisp).** Overshoot growth gone (dev
+0.012 / +0.002 / −0.011, splat −0.03 to −0.27, bsds −0.02 to −0.10, qrisp ≤ +0.005 codes) but the gain goes with it:
qrisp_train g_mid −0.08 / −0.13 / +0.14% (DISTS −0.16 to +0.51%), dev +0.30 / +0.32 / +0.31% (DISTS +0.55 to +0.96%),
splat +0.05 / +0.03 / +0.84% (DISTS +0.07 to +2.21%), bsds +0.58 / +0.26 / +0.26% (DISTS +1.2 to +1.7%). Rejected; C4's
gain needs the thin-peak headroom (P21 C-line finding confirmed at the other end). c4m22 stays the candidate.

**Temporal check of c4m22 (criterion 6) not run:** at its start the GPU driver reported "GPU is lost. Reboot the system" (2026-12-10); no result. Resume after a reboot with the same command (`_p21_temporal.py`, `P21_NOBASE=1`, variants P22a / c4m).

**c4m22 temporal default vs production (criterion 6; `claude_p22_temporal_still_c4m.json`, `_moving_c4m.json`,
`_p22_tsum.py`).** Still (3 QRISP segments), matched g_mid 1.10 / 1.15 / 1.25: amplification −0.08 / −0.05 / −0.12%,
LPIPS −0.22 / −0.58 / −0.93%, DISTS −0.58 / −0.94 / −0.89%. Moving (12): amplification −0.20 / −0.13 / +0.04%, LPIPS
−0.09 / −0.14 / −0.22%, DISTS −0.37 / −0.47 / −0.34%. Equal-Strength intensity +4.2 to +5.0% (still), +2.3 to +2.8%
(moving). Criterion 6 met.
Clarification of criterion 4, written before any held-out run: the absolute out-of-range growth is measured at equal
Strength 1.2, 1.6 and 2.0, and all three must be ≤ 0.03 codes (the strictest reading).
Splat overshoot location, c4m22 vs production at S 1.6 (`claude_p22_oorloc_c4m_splat.json`): extra excess peak centres
50% / flanks 39% / edges 10% (pixel shares 21 / 59 / 13%); luma RMSE vs reference at equal Strength peak 9.065 → 9.094,
flank 9.025 → 9.117, edge 12.339 → 12.400 (c4m is 2–5% more intense at equal Strength). Next: c4ma = c4m22 + `X_ALLOWAX 1`
(peak allowance from the axis confidence, gain from C4's), screened on splat / qrisp / gameir / dev.

**c4ma (`claude_p22_sets_c4ma.json`, partial): rejected.** splat_dev g_mid +0.10 / +0.07 / −0.25% (DISTS −0.11 to −0.32),
overshoot growth +0.034 to +0.041 codes; dev +0.38 / +0.42 / +0.35% (DISTS +0.51 to +0.66); qrisp_train −0.28 / −0.44 /
−0.37% (c4m22 −0.36 / −0.64 / −0.64); gameir as c4m22. Taking the allowance from the axis confidence costs dev and QRISP
more than it saves splat. c4m22 is frozen as the finalist (refinements c4s22, c4m25, c4ma all worse overall) and goes to
the held-out run once.

**c4m22 held-out result (`claude_p22_sets_c4m_heldout.json`, run once; shader SHA-256 `240a3d35…`): not accepted.**
LPIPS / DISTS % vs production at 25 / 50 / 75% of the matched g_mid range: qrisp_test −0.32 / −0.47 / −0.33, DISTS −0.07
to −0.62; gameir_test −0.30 / −0.45 / −0.66, DISTS −0.23 to −0.31; dlss_test −0.01 / −0.01 / −0.02 (DLSS output reads as
sharp, C4 barely acts); srgd_holdout −0.30 / −0.33 / −0.42, DISTS −0.18 to +0.18; splat_test +0.17 / +0.17 / −0.29,
DISTS +0.63 to +1.26. Overshoot growth at equal Strength 1.2 / 1.6 / 2.0 (codes): qrisp_test +0.039 / +0.050 / +0.058,
gameir_test +0.002 / +0.001 / −0.004, dlss_test ≤ +0.001, srgd_holdout ≤ 0, splat_test +0.058 / +0.071 / +0.080.
Criteria: 1 met (game mean LPIPS −0.30% g_mid / −0.32% g_full, DISTS −0.16 / −0.12%), 2 met (worst game set ≤ 0), 3 met
(splat +0.18%), **4 failed** (qrisp_test, splat_test), 5 and 6 met (dev time). Per the pre-registration c4m22 is not
promoted; the criteria are not revisited.
What the failure says (for the next design, not a rescue): at matched intensity qrisp_test's relative overshoot is lower
than production (−0.3 to −0.9%, `_p20_sets.py` read-out), so most of its equal-Strength growth is c4m being 2–5% more
intense at the same Strength. Splat_test's DISTS loss (+0.6 to +1.3%) is real at every measure. A redesign would hold
the equal-Strength intensity at production's (gain calibration) and protect splat-like content; it would need data the
C-line has not seen, because these held-out sets are now spent for it.

## W28 edge-asymmetric HDR apply (Tier 1, mirror; `_p22_w28.py`)

Hypothesis: blur happens in linear light, so the dark side of a highlight edge is lifted by spill and needs a larger
linear-light correction than the slope at the pixel gives. Variant: linear change = delta × dY/dc at c + K(m − c), m =
local mean working luma (R×R box); K = 0 is the shipped apply. Levels probe (stripes 1:4, linear-light blur 0.8,
S 1.6), PQ-code RMSE vs the sharp reference, dark / bright halves, over / undershoot as % of the step:
- R 3, K 1 vs K 0: scRGB 0.05–2000 nits 1.10 / 2.39 / 4.47 / 7.27 / 8.07 / 6.98 → 0.97 / 2.12 / 4.10 / 7.06 / 7.81 / 6.42;
  HDR10 1.24 / 2.77 / 4.87 / 6.88 / 8.01 / 7.14 → 1.12 / 2.55 / 4.59 / 6.58 / 7.74 / 6.62; HLG 0.05–50 nits 1.07 / 2.18 /
  3.55 / 6.71 → 0.93 / 1.90 / 3.07 / 6.37. Dark half improves 4–15%, bright half worsens (e.g. 500 nits 0.90 → 1.81),
  undershoot 0.2–0.5% → 0.4–2.1% of the step. K 0.5 gives about two thirds of the change.
- R 5, K 1: slightly lower RMSE (scRGB 500 nits 7.77, HDR10 7.70, HLG 5 nits 2.96) but undershoot up to 3.6% of the step
  (a dark halo forming).
Reading: the slope asymmetry is real but explains only a small part of the dark-side deficit (dark-half error stays
~10× the bright half): most of it is the 1–2 px next to the edge that a 3×3 correction at S 1.6 does not reach.
Gain 3–17% on a synthetic probe, with more undershoot; not taken to Tier 2 now (real HDR content above 80 nits with a
reference is not available, so the real-set check could only show the absence of harm). W28 edge asymmetry: documented
as a measured, modest mechanism; R 3 / K 0.5 is the candidate if HDR highlight data becomes available.

## MV1 re-read at matched intensity and MV2 reprojection variants (mirror, engine motion vectors as an oracle)

MV1 was judged at equal Strength, where P20mv is 3.8% more intense. At matched g_mid (`claude_p21_mvoracle_moving.json`,
6 moving QRISP segments) P20mv vs P20: amplification −9.1 / −10.4%, LPIPS +0.78 / +0.98%, DISTS −0.02 / −0.17% (g_mid
1.15 / 1.25); still segments unchanged. MV2 (`_p22_mv.py`, `claude_p22_mv_moving.json`), same matching, vs P20 in-place
history (g_mid 1.15 / 1.25):

| variant | amplification | LPIPS | DISTS |
|---|---|---|---|
| mvC bicubic (= MV1) | −9.1 / −10.4% | +0.78 / +0.98% | −0.02 / −0.17% |
| mvB bilinear | −6.6 / −8.3% | +0.92 / +0.93% | +0.26 / −0.39% |
| mvN nearest | −3.4 / −4.3% | +0.31 / +0.37% | −0.15 / −0.23% |
| mvH bicubic, half-life ×0.5 above 0.5 px motion | −6.2 / −7.3% | +0.42 / +0.49% | −0.15 / −0.40% |
| mvT bicubic, match tolerance ×0.5 | −3.3 / −4.5% | +0.22 / +0.35% | +0.20 / −0.01% |
| P20 in-place history vs spatial (reference) | −2.2 / −2.0% | +0.22 / +0.17% | −0.35 / −0.37% |

Every variant, and the shipped history itself, lies on one frontier of about −1% amplification per +0.1% LPIPS: the cost
is not the interpolation (nearest and bilinear do not beat bicubic) but carrying the previous, less-converged TAAU
frame's correction into moving content. Motion compensation extends the shipped trade into motion (where the match test
now rejects history) rather than dominating it, and the shader has no motion vectors (in-shader estimation would sit
below this oracle). Not pursued; documented. A user who prefers stability already has the Stability control on the
same frontier for still content.

## Fresh held-out set (built 2026-12-10, owner-approved; `fresh_data.py`)

The held-out sets used by M1q and c4m22 are spent for the lines that saw them. New held-out data, from material already
on disk that no sharpener has been evaluated on (checked: every script that reads QRISP training segments uses the
12-spread spatial picks or the 6-spread temporal picks; the only all-segment reader, `_v2_static_scan.py`, ran no
sharpener; GameIR sequences are chosen with no frame among gameir_train's 48 picks):
- **qrisp_fresh:** 36 QRISP training-scene segments outside the spatial and temporal picks (up to 4 per scene, same scene
  exclusions and duplicate rule), arm_data TAAU input vs 1080p Enhanced reference, 3 tiles per segment, fh6 acceptance rule.
- **gameir_fresh:** 28 GameIR train-shard sequences (towns of the train shard), middle frame of each, Lanczos-3 ×2 in
  linear light vs the 1440p render, 3 tiles per frame, same acceptance rule.
- **fh6_test:** fh6_data's frozen test split (FSR 4.1.1 vs native TAA; never used in P20–P22).
Correlation caveat: qrisp_fresh and gameir_fresh share scenes / towns with the dev splits (different segments and
sequences), so they test new frames of known content, not new content; fh6_test is new content for P22.
Access rule: before a frozen candidate's held-out run only the acceptance report (`python fresh_data.py split out.json`,
no sharpener) may be read. Each candidate line gets one held-out run; its criteria are written here first. Tile counts (acceptance
reports `claude_p22_fresh_gameir_accept.json`, `claude_p22_fresh_qrisp_accept.json`, no sharpener): gameir_fresh 64 / 84
(towns 01–04: 16 / 12 / 21 / 15), qrisp_fresh 54 / 108 (9 scenes, 1–10 each; SunTempleBush none). Held-out runs use
every accepted tile (`P20_TILES=200`).

## T12 frame-rate normalisation (W29; `X_FPSNORM 21`, variant `fpsn`)

The applied temporal correction is scaled by 1 / (1 + 0.021 log2(16.67 / frame ms)) (still-camera intensity grows about
2.1% per frame-rate doubling, P21 A6b); history dynamics unchanged. Still segments at 240 / 120 / 60 / 30 fps
(`claude_p22_temporal_still_fpsn_ms*.json`, vs production at each rate): equal-Strength g_mid at S 0.8 1.1442 / 1.1443 /
1.1441 / 1.1443 (production 1.1505 / 1.1475 / 1.1440 / 1.1411), S 1.5 1.2379 / 1.2391 / 1.2397 / 1.2407 (production
1.2481 / 1.2442 / 1.2397 / 1.2355): the frame-rate spread of intensity falls 4–30×. At matched g_mid: amplification
within −0.02 / +0.18%, LPIPS within −0.06 / +0.15%, DISTS within −0.03 / +0.12%. Consistency gain at no measured
quality cost; moving content at other rates is not modelled by the harness (camera motion per frame fixed). Candidate
P22 component (Tier 2: compile, cost).

## Dev screens on today's defaults (vs production, `_p21_rescore.py`)

**pspm (ps100np on P21's ceiling; `claude_p22_sets_pspm.json`).** splat_dev g_mid −1.59 / −1.60 / −1.91% (DISTS −1.41 to
−1.54), bsds −0.25 to −0.33%, dev −0.12 to −0.17%, srgd −0.04 to −0.08%, qrisp / fh6 ≈ 0, **gameir +0.12 / +0.16 / +0.15%**.
Overshoot growth splat +0.14 / +0.18 / +0.20 codes (S 1.2 / 1.6 / 2.0), others ≤ +0.023. Strong on splats and photos,
slightly negative on the primary (game) domain: not a P22 candidate alone.
**dr7pm (D7 on P21's ceiling; `claude_p22_sets_dr7pm.json`).** Game sets: gameir −0.12 / −0.13 / −0.13% (DISTS −0.23 /
−0.24), qrisp −0.17 / −0.24 / −0.23%, qrisp2 −0.25 / −0.26 / −0.22% (DISTS −0.23 to −0.29), fh6 −0.05 / −0.09 / −0.22%,
srgd −0.03 to −0.06%; secondary: dev +0.08 / +0.09 / +0.01%, splat +0.25 / +0.28 / +0.17%, bsds +0.50 / +0.42 / +0.26%.
Overshoot growth ≤ +0.028 codes on every set. Smaller game gain than c4m22 but within all pre-registered limits so far.
Next: c4mk (c4m22 with Strength × 0.975, the dev-fitted factor that gives production's equal-Strength intensity: game
sets need 0.93–1.00, mean 0.974; `X_SGAIN`) and dr7ps (D7 + ps100np: pspm's splat / photo gain against D7's losses there).

**c4mk (`claude_p22_sets_c4mk.json`).** LPIPS / DISTS % at matched g_mid (25 / 50 / 75%): gameir −0.35 / −0.54 / −0.72
(DISTS −0.39 to −0.46); qrisp −0.34 / −0.61 / −0.65 (−0.19 to −0.43); qrisp2 −0.48 / −0.51 / −0.47 (−0.27 to −0.41);
fh6 −0.16 / −0.31 / −0.55 (−0.35 to −1.05); srgd −0.00 / −0.16 / −0.32 (−0.27 to −0.40); dev +0.16 / +0.12 / −0.18
(DISTS −0.16 to −0.73); splat −0.15 / −0.05 / −0.53 (−0.54 to −0.63); bsds +0.21 / +0.30 / +0.06 (+0.32 to +0.55); same
sign at matched g_full. Overshoot growth at equal Strength 1.2 / 1.6 / 2.0 (codes): gameir −0.036 / −0.051 / −0.068,
qrisp +0.010 / +0.013 / +0.014, qrisp2 +0.008 / +0.010 / +0.011, fh6 +0.007 / +0.012 / +0.016, srgd ≤ 0, dev +0.022 /
+0.030 / +0.035, splat −0.008 / −0.014 / −0.026, bsds +0.023 / +0.026 / +0.026. Holding production's equal-Strength
intensity keeps the matched-intensity gain and removes most of the equal-Strength overshoot growth that failed c4m22.
**dr7ps (`claude_p22_sets_dr7ps.json`).** gameir +0.01 to +0.03% (DISTS −0.21 to −0.26), qrisp −0.18 to −0.25%, qrisp2
−0.16 to −0.24%, fh6 −0.05 to −0.23%, srgd −0.07 to −0.15%, dev −0.04 to −0.16%, splat −1.33 to −1.75%, bsds +0.18 to
−0.08%; splat overshoot growth +0.16 / +0.20 / +0.23 codes. Dominated by c4mk on the game sets; not pursued.

**c4mk is the P22 finalist (frozen: `ext/p21work/AcuityP21v_c4mk.fx`).** Pre-registered criteria for its single run on
the fresh held-out set (written before any fresh-set run of any candidate). Sets: qrisp_fresh, gameir_fresh, fh6_test,
every accepted tile, B vs production at matched g_mid and matched g_full (25 / 50 / 75% of the overlapping range):
1. Mean LPIPS change over the three sets ≤ −0.15% at both matched measures, and mean DISTS change ≤ 0.
2. No set worse than +0.30% LPIPS at any matched point.
3. Overshoot growth (mean out-of-range excess) at equal Strength 1.2, 1.6 and 2.0 ≤ 0.03 codes on every set.
4. Pixels whose excess grows by > 2 codes at Strength 1.6 ≤ 0.30% on every set (`_p22_oorvis.py`).
5. Dev-time, before the run: thin probe impulse gain ≤ production + 0.010 and grain-noise std growth ≤ 0.10 codes
   (S ≤ 2.4); temporal default on the QRISP still / moving dev segments at matched g_mid: amplification ≤ +1%, LPIPS
   ≤ +0.2%.
c4mk dev-time criterion 5 (`claude_p22_thin_c4mk.json`, `claude_p22_temporal_{still,moving}_c4mk.json`): impulse gain
≤ production + 0.007; grain-noise std growth ≤ +0.061 codes (σ 0.7, grain 1.5, S 2.4: gain 1.201 → 1.242); thin-line RMSE
within −0.13 / +0.12 codes. Temporal default at matched g_mid 1.10 / 1.15 / 1.25: still amplification −0.08 / −0.05 /
−0.12%, LPIPS −0.21 / −0.54 / −0.88%, DISTS −0.57 / −0.91 / −0.81%; moving amplification −0.18 / −0.13 / +0.05%, LPIPS
−0.07 / −0.14 / −0.20%, DISTS −0.36 / −0.47 / −0.34%; equal-Strength intensity +2.3 to +2.5% (still), +0.4 to +0.5%
(moving). Criterion 5 met; fresh held-out run started (shader SHA-256 `ea4529e6…`).

c4mk fresh held-out run interrupted at the owner's request (2026-12-10 22:26, gaming session) before any split finished; no result was written or read, so the rerun is still its single held-out run.
