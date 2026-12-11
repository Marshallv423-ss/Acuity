# P21 research record

Goal (owner, 2026-12-09): P21 must restore detail more selectively than P20 (not sharpen harder). The owner's
external assessment was not available to Claude as a document (not in the repository, `E:\sharpening`, Downloads,
Desktop or Documents); its proposals are taken from the owner's instructions and `/goal` text and treated as
hypotheses. Baseline: P20 (`baselines/AcuityP20.fx`, SHA-256 `c9ff4cc8…`). Research shader:
`experimental/AcuityP21x.fx` (P20 + `X_*` switches; defaults reproduce P20: pixel spaces 1–4, compute and temporal
0 codes, `_p20_parity.py`; after the S1np restructuring of the support variable the pixel path differs from P20 by
≤ 6e-7 in float (≤ 0.0002 codes, compiler operation order; compute and temporal still exactly 0,
`claude_p21_parity_q3.log`); a production change is written fresh and parity-checked against P20). Variants: `_p21_variant.py NAME X_A=v` → `ext/p21work/`.

Tools added: `_p21_temporal.py` (QRISP TAAU still / moving segments with P20 and P20 T as references),
`_p21_summary.py` (matched g_mid read-out vs P20 / P20 T plus the equal-Strength intensity bias), `_p21_thin.py`
(thin lines vs impulses and grain).

## Audit A1 P20's growing-correction rule (demonstrated bias)

P20 sets the history weight to 0 when the current correction grows with the same sign and blends otherwise
(`delta + w·clamp(history − delta, ±radius)`). The rule is asymmetric: upward excursions of a noisy correction pass
unfiltered, downward ones are pulled back toward the (stored, already raised) history, so the history follows an
upper envelope. **Measured** (existing runs, `claude_p20_temporal_still_grow.json` / `_moving_grow.json`; equal
Strength, (g_mid − 1) of the temporal output vs the history-free output of the same frames): still segments
**+5.0 / +4.3 / +2.7%** at S 0.8 / 1.5 / 3.2 (range +1.4 to +7.6% per segment); P19's symmetric history −2.5 / −2.9 /
−3.9% (its lag); moving segments +0.4%. So P20 sharpens a still view about 4–5% more than the same view in motion at
the same setting. The matched-g_mid comparisons in P20_RESEARCH.md compensate for this intensity shift, so they
do not show whether the envelope itself costs quality; candidates below test that.

## Audit A2 Grain support at thin-line centres (demonstrated; reach measured)

The luma term's grain support is edge² / (edge² + threshold²) with edge = (|e − w| + |s − n|) / 4, the central
gradient, and threshold ≥ the regional noise floor (Grain protection 0 by default). At the centre of a symmetric
thin line or dot edge ≈ 0, so the support → 0 wherever the noise floor is nonzero. Reach (16 tiles per set, CPU
mirror of the support and of the regional noise floor; thin-peak pixels: centre a peak along an axis or diagonal by
> 0.3 of the 3×3 range, range > 8 codes): support < 0.5 on 28% of thin-peak pixels on dev (noise floor median 0.25,
p90 3.35 codes), 20% splat_dev, 8% fh6_dev, 5% gameir_train, 1% qrisp_train (noise floor ≈ 0). Part of these peaks
are noise, where suppression is intended. Candidate S1 (`X_PEAKSUP`, % scale): directional line support: a peak
counts as structure when its two neighbours along one of 4 orientations are peaks across the same direction
(bright or dark; texels already read); edge = max(edge, k·line). An isolated impulse has no such support.

## Audit A3 Kernel angular response (demonstrated)

Analytic frequency response of the pixel-scale detail kernel CROSS·near + DIAGONAL·diag + OUTER·far: HQ axis /
diagonal response ratio 1.06 / 1.18 / 1.22 / 1.23 / 1.21 at 0.10 / 0.20 / 0.25 / 0.30 / 0.35 cycles/px (axis stronger;
Fast 1.06–1.28); the band term's 5×5 high-pass is the reverse (diagonal 1.06× at 0.20, 1.25× at 0.30, 2.0× at
Nyquist). A least-squares refit of the same three taps to P20's radial-mean response over 0.02–0.35 c/px gives
CROSS 3.7014, DIAGONAL 0.0754, OUTER −0.4114 with axis/diagonal 1.01–1.05 over that range (1.24 at 0.45, where the
Nyquist protection acts). Candidate F1 (`X_ISO=1`, HQ only, other constants unchanged). Whether rotation consistency
improves restoration is tested (`_p21_angular.py`, sets), not assumed: the P9 fits were made on data whose
orientation statistics may favour the axes.

## Audit A4 Chroma luminance leakage (demonstrated; negligible)

The chroma step (a luma-free RGB band high-pass of the colour differences) is clamped per channel to the 3×3 range
and the result is clipped by `saturate`, so its luma is not exactly 0. Mirror on 16 tiles per set (S 0.8, chroma
weight 1, support 1): mean leak 0.004–0.010 codes, p99 0.05–0.14, max 1.5–3.0 codes (dev, fh6_dev, gameir_train,
srgd_test, qrisp_train); 2–4% of the chroma step where it is active. The `saturate` adds < 0.001 codes on average.
Joint vector limiting (one scale for all channels, luma-free) would shrink the chroma step by 21–56% (mean 0.144 →
0.063 codes on dev, 0.241 → 0.184 gameir): a different, weaker term, not a correction of the leak. **Not pursued**:
the leak is two orders below the luma correction and below one code at p99.

## T1 Growth-rule alternatives (still segments; no candidate adopted)

`_p21_temporal.py still` (`claude_p21_temporal_still_t1.json`, summary `claude_p21_summary_still_t1.json`; 3 QRISP
still segments, Strength grid, read-out vs P20 T at matched g_mid 1.10 / 1.15 / 1.25; Stability 0.65):

| variant | amplification | LPIPS | DISTS | intensity bias S 0.8 / 1.5 |
|---|---|---|---|---|
| P20 T | 0 | 0 | 0 | +4.99 / +4.33% |
| gtau100 (growth within 1× radius smoothed) | −2.3 / −2.5 / −1.9% | +0.47 / +0.48 / +0.49% | −0.12 / −0.14 / −0.08% | −0.33 / +0.09% |
| gtau300 (3× radius) | −3.0 / −3.8 / −4.2% | +0.71 / +0.83 / +0.82% | −0.11 / −0.28 / −0.53% | −1.63 / −1.70% |
| gstep50 (growth slew ≤ 0.5 radius / frame) | −0.3 / −0.9 / −3.3% | +0.03 / +0.08 / +0.37% | +0.01 / +0.11 / +0.25% | +4.17 / +2.25% |
| shrink50 (half the pull on shrinking corrections) | +0.1 / +0.4 / +1.3% | +0.01 / +0.01 / −0.01% | ≈ 0 | +4.97 / +4.06% |

The innovation gate removes A1's intensity bias and cuts shimmer a further 2–4%, but LPIPS rises 0.5–0.8% while
DISTS falls 0.1–0.5%: at matched mid-band gain LPIPS prefers P20's envelope (the follow-the-maximum history keeps
the converged TAAU detail of the last frames), DISTS slightly prefers the unbiased mean. The slew limit and the
shrink radius do not move the frontier. **Not adopted** (metric split, no clear gain); A1 is a real but benign
property at matched intensity. Remaining temporal levers (sign-change pull, tolerance, all-tier match) are tested
separately.

## Angular probe and the source of P20's angular spread

`_p21_angular.py` (sinusoidal Siemens star, 96 cycles; Gaussian σ 0.8 / 1.2, bicubic 0.67× down + up; recovery =
output / reference modulation per radial frequency and 4 sectors; `claude_p21_angular.json`): P20 adds angular spread
the input does not have (σ 0.8, S 1.6, 0.25 cycles/px: input 1.005, output 1.177) with the **axis sector weakest**
(0°: 0.562, 22.5°: 0.662, 45°: 0.615). Ablations on the star (S 1.6): ACUITY_TANGENT=0 identical; Stability 0 (no
fine-pattern protection) widens the axis deficit (0.623 vs 0.902); softness gate 1.0 everywhere (pixel-scale term),
limiter attenuation 4–10%; Overshoot 0.2 lifts the axis sector somewhat (0.562 → 0.598).

- **F1 isotropic detail kernel (`X_ISO=1`): rejected.** Output within ±0.1 codes RMSE and ±0.01 recovery of P20 on
  every band (`claude_p21_angular.json`): the 3-tap anisotropy (A3) is not what limits the output.
- **F2 rotation-consistent peak allowance (`X_ISOPEAK` 1 = |−1.4427 near + 1.3131 diag + 0.6798 far|, 2 = max with
  |far|): rejected.** |far| is 1.19 / 1.33 / 1.61× larger for diagonal than axis gratings at 0.16 / 0.20 / 0.25 c/px,
  but replacing it changes output by ≤ 0.03 codes RMSE (`claude_p21_angular_ip.json`). The fit also collapses on
  pixel-scale diagonal lines (0.1× |far| on an ideal 1 px diagonal).

## Audit A5 Slope-overlap confidence is anisotropic (demonstrated; the main angular deficiency)

The HQ confidence ratio 2·Σoverlap / ΣTV uses 18 horizontal and vertical triplets. For a sinusoid of frequency f at
angle θ the horizontal / vertical triplets see the projected frequencies f·|cos θ| and f·|sin θ|, so an oblique
pattern reads smoother than an axis pattern of the same frequency. Analytic ratio (mean over phase) at 0 / 22.5 /
45 / 67.5°: f 0.16: 0.518 / 0.629 / 0.652 / 0.629; f 0.20: 0.413 / 0.546 / 0.571 / 0.546; f 0.25: 0.293 / 0.450 /
0.473 / 0.450. With RATIO 0.2258 / TRANSITION 0.3045 the gain factor lerp(BASE, 1, confidence) is 0.73 vs 1.00 at
0.20 c/px and 0.45 vs 0.82–0.87 at 0.25: the confidence (Acuity's blur vs fine-pattern discriminator) protects axis
fine patterns more than oblique ones of the same frequency. This matches the star's sector order. With the 18
diagonal triplets of the same 3×3 block added (equal weight, `X_DIAGRATIO=1`, pixel path; 4 extra cue fetches) the
analytic spread falls from 1.38 to 1.13 at 0.20 c/px (1.62 → 1.23 at 0.25); axis values unchanged, oblique values
move to them. Star (`claude_p21_angular_dr.json`, S 1.6): upscaled input (where P20 overshoots oblique detail,
recovery > 1) RMSE 16.43 → 14.10 (0.20 c/px), 15.74 → 13.92 (0.25), spread 1.42 → 1.26; Gaussian σ 0.8 (recovery
< 1 everywhere) RMSE 11.29 → 12.12 (lower oblique gain). Real sets at matched g_mid decide (queued).

## Audit A6 Frame-rate dependence (toy model; real-sequence check pending)

Monte-Carlo of P20's per-pixel update at a still pixel (true correction 0.02, i.i.d. per-frame noise σ 0.006,
radius 0.01, Stability 0.65; `delta + w·clamp(history − delta, ±radius)`, w = 2^(−ms / 46 ms)): P20's growth rule
gives intensity bias +9 / +19 / +18 / +22% and flicker factor 0.67 / 0.66 / 0.65 / 0.65 at 30 / 60 / 120 / 240 fps;
the symmetric rule (P19) −4 / −4 / +1 / +1% and 0.58 / 0.56 / 0.45 / 0.45. The half-life is in milliseconds, but
the per-frame radius clamp and the growth rule act per frame, so neither rule is exactly frame-rate independent;
P20's flicker reduction is nearly constant while its upward bias halves at 30 fps. Model only (real noise is not
i.i.d. and real bias at 60 fps is +5%, A1).

**D1 result (`X_DIAGRATIO=1`, `_p20_sets.py`, `claude_p21_sets_dr1.json`, B vs P20 at matched g_mid, 16 tiles):**
dev LPIPS +0.57% DISTS +2.59% overshoot (oor) −3.6% (g 1.25); fh6_dev −0.18% / −0.10% / −0.3%; gameir_train −1.54 /
−1.78% LPIPS, DISTS −0.09 / +0.61%, oor −2.5%; qrisp_train +0.10 / +0.26%, DISTS +0.51 / +0.89%; splat_dev +1.66 /
+0.98 / +2.75% LPIPS, DISTS +3.1 to +5.0%, oor −1.8 to −3.5%; srgd_test −0.01 / +0.63 / +1.90% LPIPS, DISTS +0.9 to
+2.0%. Run stopped before bsds_val and the crossing check (the verdict could not change). **Rejected:** the
rotation-consistent confidence protects oblique detail more (less overshoot everywhere) but loses perceptual quality
on 4 of 6 sets; the fitted RATIO / TRANSITION are calibrated to the axis-only ratio, and a refit of the confidence
mapping would be a new estimator fit (BSDS train / val), not a correction. A5 stays a documented property.

## Audit A7 Regional noise estimator: minimum vs robust alternatives (measurement; P20 kept)

Per 64 px cell, the 64 block means of |2×2 checker| (full density on CPU-side tensors) on 12 tiles per set, with
known Gaussian grain added to the luma; estimator / (2σ·√(2/π)), median [p10–p90] over cells. Clean renders
(qrisp_train): min 0.72–0.74 [0.63–0.82], p5 0.81–0.84, p10 0.85–0.87 [0.81–0.95], mean of lowest 4 0.77–0.79, p25
0.92–0.95. Textured photographs (bsds_val), σ 1 / 2 / 4: min 1.15 [0.78–1.89] / 0.93 / 0.81, p10 1.71 [0.97–3.40] /
1.20 / 1.00, p25 2.40 [1.05–6.01] / 1.50 / 1.16 (fh6_dev and dev in between). The minimum is biased low by a nearly
constant factor on pure grain (absorbed by the fixed noise gain and the support calibration) and is the least
texture-contaminated on detailed content; percentiles trade that robustness for less bias. **P20's minimum is kept**
(no candidate; a percentile would raise the floor on textured cells and remove real detail, the opposite of S1).

## Audit A8 Green-only cue vs luma (measurement; P20 kept)

Per-pixel HQ confidence from the 18 triplets computed on luma vs on green (12 tiles per set, pixels with total
variation > 32 codes): mean |difference| 0.046 dev, 0.042 fh6_dev, 0.027 gameir_train, 0.022 bsds_val, 0.016
qrisp_train, 0.015 srgd_test, 0.011 splat_dev; > 0.25 on 3.3 / 3.8 / 1.1 / 0.7 / 0.5 / 1.6 / 0.1% of those pixels.
The green cue's deviation is real on red / blue structure but affects a few percent of pixels by a quarter of the
confidence range; a luma or colour-aware cue costs 2 extra channels per tap in the 18-triplet estimator and the
regional sites. **Not pursued** (no measurable reach to justify the cost).

## T2 Confidence-targeted stabilisation (still segments; promising)

Idea: still-camera shimmer comes mainly from fine patterns and aliasing, where the slope-overlap confidence is low;
P20 stabilises every pixel alike, and T1 showed that slowing the whole history costs LPIPS. `X_CONFSTAB=k`:
half-life × (1 + k/100 · (1 − confidence)); `X_CONFRAD=1` also scales the pull radius. `X_FLIPR=200`: double pull
radius on sign changes. `claude_p21_temporal_still_t2.json` (variants only; P20 / P20 T rows from t1), summary
`claude_p21_summary_still_t2.json`, vs P20 T at matched g_mid 1.10 / 1.15 / 1.25:

| variant | amplification | LPIPS | DISTS | bias S 0.8 |
|---|---|---|---|---|
| cs100 | −0.48 / −0.69 / −0.87% | −0.05 / −0.13 / −0.23% | −0.02 / −0.07 / −0.17% | +5.56% |
| cs200r | −0.80 / −1.17 / −1.73% | −0.09 / −0.21 / −0.34% | −0.06 / −0.12 / −0.29% | +5.96% |
| cs300 | −1.03 / −1.46 / −1.80% | −0.10 / −0.27 / −0.44% | −0.08 / −0.17 / −0.31% | +6.28% |
| flip200 | −0.03 / −0.23 / −1.47% | 0.00 / 0.00 / +0.03% | −0.02 / −0.06 / −0.24% | +4.97% |

The first temporal change that lowers shimmer, LPIPS and DISTS together (monotone in k); colour amplification
−0.02 to −0.08%. It slightly raises A1's equal-Strength bias (+5.0 → +6.3% at k 300). Stronger settings (600,
1000, 600 with radius) queued; moving segments, ghost trails and the start-stop transient must be checked before
any adoption (longer half-life where confidence is low could lengthen trails on moving fine detail, although the
match still rejects changed neighbourhoods).

## S1 Directional line support on real sets (matched g_mid; overshoot under investigation)

`_p20_sets.py` (16 tiles per set, pixel path, B vs P20): **ps200** (`claude_p21_sets_ps200.json`): dev LPIPS −0.99 /
−1.23%, DISTS −1.87 / −2.33%, oor +2.5 / +1.7% (g 1.25 / 1.35); fh6_dev −0.13% / −0.40% / +0.3%; gameir_train
+0.20 / +0.24 / +0.25% LPIPS, DISTS ±0.08%, oor +0.3%; qrisp_train −0.02 to −0.05%; splat_dev −2.27 / −2.65 / −3.81 /
−4.33% LPIPS, DISTS −2.2 to −3.5%, oor +1.4 to +3.3%; srgd_test −0.02 to −0.18%, oor 0; bsds_val −1.49% / −0.84% /
+3.7%. Detail RMSE lower on all 7. **ps200np** (line support for the correction only; peak allowance keeps P20's
support; `claude_p21_sets_ps200np.json`): dev −0.17 / −0.17% LPIPS, DISTS −0.40 / −0.34%, oor +0.5 / +0.2%; splat_dev
−1.99 / −2.09 / −2.57 / −2.25%, DISTS −1.6 to −2.0%, oor +2.1 / +2.2 / +1.0 / +0.4%; bsds_val −0.35 / −0.22%, DISTS
−0.61 / −0.42%, oor +2.6 / +1.7%; fh6_dev −0.01%; gameir_train +0.17 / +0.19 / +0.16%, oor +0.2%; srgd_test −0.02 to
−0.14%, oor 0; qrisp_train −0.01%. Most of ps200's dev / bsds gain came with the extra headroom; splat keeps most of
it. Overshoot vs the reference still rises where the support acts: `_p21_oorloc.py` locates the extra excess (line
centres vs flanks vs edges) before a decision.

## E1 Skip inactive tangent-detail work (accepted for any P21 build; speed alone does not promote)

`X_TDSKIP=1`: uniform `[branch]` in `AcuityTangentDetailTerm` returns 0 when Strength ≤ `_ACUITY_DETAIL_RAMP_START`
(1.2), where the term's weight is already exactly 0; skips 2 bilinear pre-pass fetches and the regional lookup.
Parity (`claude_p21_parity_tdskip.log`): compute and temporal 0 vs P20 at S 0.8 and 2.0; pixel ≤ 6e-7 (the research
file's S1np residual, not the skip). Timing on an idle GPU (`claude_p21_time_tdskip.json`, `_p20_time.py`, default
Strength 0.8, 36 cells: 4K / 1080p × sharp / soft × SDR / scRGB / HDR10 × pixel / compute / temporal): −0.2 to −5.4%
in 34 cells (largest on the pixel path: 4K −2.2 to −5.4%), +0.1% in 2 temporal cells (noise). The first run was taken
while another GPU workload was active and is kept only as `claude_p21_time_tdskip_contended.*`.

T3 (`claude_p21_temporal_still_t3.json`, summary `claude_p21_summary_still_t3.json`), vs P20 T at g_mid 1.10 / 1.15 / 1.25:
cs600 amp −1.46 / −2.09 / −2.51%, LPIPS −0.12 / −0.35 / −0.57%, DISTS −0.12 / −0.25 / −0.36%; cs1000 amp −1.81 /
−2.57 / −3.03%, LPIPS −0.13 / −0.41 / −0.67%, DISTS −0.15 / −0.30 / −0.36%, colour amp −0.10 to −0.17%; cs600r ≈ cs600
(amp −3.06% at 1.25, LPIPS slightly worse than cs600). Still monotone in k with diminishing steps. The equal-Strength
bias grows with k (S 0.8: P20 T +4.99%, cs600 +6.94%, cs1000 +7.50%; S 1.5: +4.33 / +5.69 / +6.04%): a longer
half-life on low-confidence pixels keeps more of the growing-correction history. Queued: moving segments and ghost /
trail checks for cs300 and cs1000; cs1000 combined with the innovation gate (gtau100, which removes the bias) on stills.

S1 overshoot location (`_p21_oorloc.py`, S 1.6, 16 tiles, extra out-of-range excess of B over P20 by input class;
`claude_p21_oorloc_ps200np.json`, `claude_p21_oorloc_ps200.json`): ps200np peak centre 97 / 94 / 94%, flank 3 / 5 / 5%,
edge 0–1% (splat_dev / bsds_val / dev); ps200 98 / 92 / 90%, flank 2 / 7 / 9%. Peak centres are 21–33% of pixels and
flanks 54–59%. The extra overshoot is not haloing: it is restored thin peaks exceeding the reference's 3×3 range at
the peak itself. Whether those peaks move closer to or past the reference is measured next (per-class luma RMSE,
`claude_p21_oorloc_ps200np_rmse.json`, including gameir_train).

T4 moving segments (12, `claude_p21_temporal_moving_t4.json`; P20 / P20 T rows reused from P20's moving run,
`claude_p21_temporal_moving_base.json`; summary `claude_p21_summary_moving_t4.json`), vs P20 T at g_mid 1.10 / 1.15 /
1.25: cs1000 amp −0.07 / −0.11 / −0.13%, LPIPS +0.01 / +0.02 / +0.01%, DISTS −0.02 / −0.03 / −0.03%; cs300 amp −0.04 to
−0.07%, LPIPS 0 to +0.01%. Bias S 0.8: P20 T +0.36%, cs300 +0.44%, cs1000 +0.51%. Neutral on moving content: the
neighbourhood match already rejects most history there, so the confidence term only acts where the view is steady.

T4 ghost / trails (`_p20_ghost.py`, `claude_p21_ghost_cs.json`; "P18 T" in the log = P20 T here), 8-bit codes, mean /
p99 / max:

| case | P20 T | cs300 | cs1000 |
|---|---|---|---|
| fh6 cut S 0.8 / 2.0 | 0 / 0 / 0.5; 0 / 0 / 0.8 | 0 / 0 / 1.5; 0 / 0 / 1.9 | 0 / 0 / 2.2; 0 / 0 / 2.3 |
| dawnwalker cut S 0.8 / 2.0 | max 0.4 / 0.5 | max 2.0 / 2.1 | max 4.5 / 4.7 |
| fh6 disocclusion S 0.8 | 0.020 / 0.43 / 3.4 | 0.025 / 0.56 / 4.0 | 0.028 / 0.63 / 4.2 |
| dawnwalker disocclusion S 0.8 / 2.0 | 0.014 / 0.019 mean | 0.021 / 0.029 | 0.024 / 0.034 |
| fh6 subpixel pan S 0.8 / 2.0 | 0.129 / 0.143 mean, p99 2.34 / 2.92 | 0.200 / 0.206, 3.26 / 3.69 | 0.256 / 0.247, 3.95 / 4.16 |
| dawnwalker subpixel pan S 0.8 / 2.0 | 0.145 / 0.185, p99 2.12 / 2.61 | 0.312 / 0.335, 3.68 / 3.96 | 0.437 / 0.427, 4.45 / 4.55 |

**Rejected as is:** subpixel-pan trails grow 1.4–3.0× (cs1000 worse than P17 T on dawnwalker), disocclusion +25–70%,
cut outliers up to 4.7 codes. The 12 real moving segments did not show it (neutral), but the synthetic pan is the
designed worst case and the cost is too large for the still-view gain. Refinement queued: the stretch scaled by the
neighbourhood match (X_CONFMATCH 1: × match²; 2: × saturate(2·match − 1)), cs1000m1 / cs1000m2, ghost and still.

T5 cs1000 + innovation gate (cs1000g = X_CONFSTAB 1000, X_GMODE 1, X_GTAU 100; `claude_p21_temporal_still_t5.json`,
summary `claude_p21_summary_still_t5.json`), vs P20 T at g_mid 1.10 / 1.15 / 1.25: amp −3.72 / −4.55 / −4.44%, LPIPS
+0.71 / +0.70 / +0.52%, DISTS +0.01 / +0.03 / +0.05%; bias S 0.8 +0.02% (removed). The effects add: the gate's LPIPS
cost remains and the confidence term's LPIPS gain disappears. Not adopted (metric split, and cs1000 alone trails).

T6 match-gated stretch (`claude_p21_ghost_csm.json`), mean / p99 / max codes, P20 T → cs1000 → cs1000m1 → cs1000m2:
cuts: max 0.5 → 2.2 → 0.7 → 0.5 (fh6 S 0.8), 0.4 → 4.5 → 0.4 → 0.4 (dawnwalker S 0.8), m2 = P20 T at S 2.0 too;
disocclusion mean fh6 0.020 → 0.028 → 0.026 → 0.026 (S 0.8), 0.027 → 0.038 → 0.036 → 0.035 (S 2.0); dawnwalker 0.014 →
0.024 → 0.020 → 0.019 (S 0.8), 0.019 → 0.034 → 0.028 → 0.026 (S 2.0); subpixel pan mean fh6 0.129 → 0.256 → 0.187 →
0.159 (S 0.8), 0.143 → 0.247 → 0.191 → 0.166 (S 2.0); dawnwalker 0.145 → 0.437 → 0.261 → 0.177 (S 0.8), 0.185 → 0.427 →
0.287 → 0.213 (S 2.0). m2 removes the cut outliers and most of the pan cost, but pans still trail +15–23% and
disocclusions +30–40% vs P20 T. The trailing sits on pixels the match accepts, so the match cannot gate it away.

T6 still segments (`claude_p21_temporal_still_t6.json`, summary `claude_p21_summary_still_t6.json`), vs P20 T at g_mid
1.10 / 1.15 / 1.25: cs1000m1 amp −1.06 / −1.46 / −1.74%, LPIPS −0.13 / −0.28 / −0.42%, DISTS −0.04 / −0.13 / −0.23%;
cs1000m2 amp −0.77 / −1.02 / −1.18%, LPIPS −0.10 / −0.17 / −0.23%, DISTS −0.02 / −0.07 / −0.11%; bias S 0.8 +6.41 /
+6.02% (P20 T +4.99%). Gating keeps about 40% (m2) to 60% (m1) of the still-view gain.

**T line decision: confidence-targeted stabilisation not adopted.** The least-trailing form (cs1000m2) buys about 1%
less still-camera shimmer and −0.1 to −0.2% LPIPS for +15–23% subpixel-pan trails, +30–40% disocclusion trails and
+1.0% equal-Strength bias; moving segments are neutral. Trails are an explicit goal metric and P20's own trail
reduction over P19 (32–47%) would be partly given back. The finding stands as a documented trade-off: low-confidence
(aliased, fine-pattern) pixels drive still-camera shimmer, but every history stretch tested also slows convergence on
pixels the neighbourhood match accepts. A per-pixel convergence signal (not available without motion vectors or extra
history state) would be needed to separate the two.

S1 peak error (`_p21_oorloc.py`, per-class luma RMSE vs reference, codes, P20 → ps200np, 16 tiles):
equal Strength 1.6 (`claude_p21_oorloc_ps200np_rmse.json`): peak centres splat_dev 9.069 → 9.383, bsds_val 6.132 →
6.167, dev 9.847 → 9.864, gameir_train 11.881 → 11.909; flank, edge and other unchanged (≤ 0.006). Matched intensity on
splat_dev (the only set where ps200np raises g_mid materially: P20 needs S 1.675 for ps200np's S 1.6;
`claude_p21_oorloc_ps200np_matched.json`): peak 9.251 → 9.383 (+1.4%), flank 9.156 → 9.030 (−1.4%), edge 12.466 →
12.341 (−1.0%), other 9.758 → 9.757; pixel-share-weighted RMSE about −0.65%. Line support moves flanks and edges
toward the reference but restores line centres slightly past it, which is what the oor rise measures. CLAUDE.md
requires overshoot not to rise, so a weaker setting (ps100np) is screened next, with the thin-line / impulse probe.

ps100np (X_PEAKSUP 100, X_PEAKNP 1; `claude_p21_sets_ps100np.json`), B vs P20, matched g_mid: splat_dev LPIPS −1.56 /
−1.65 / −1.99 / −1.71%, DISTS −1.43 / −1.54 / −1.44 / −1.15%, oor +1.6 / +1.6 / +0.7 / +0.2% (g 1.15–1.45); bsds_val
−0.39 / −0.23%, DISTS −0.55 / −0.35%, oor +1.9 / +1.2%; dev −0.13 / −0.13%, DISTS −0.33 / −0.27%, oor +0.3 / +0.1%;
gameir_train +0.13 / +0.14 / +0.12%, DISTS +0.02 / −0.01 / −0.05%, oor +0.1%; srgd_test −0.02 / −0.06 / −0.11%, oor 0.
Detail RMSE lower on all 5. Overshoot falls roughly with the gain (splat), less than the gain on bsds.
Thin-line probe (`claude_p21_thin_np.json`; P20 → ps100np → ps200np): clean lines identical; σ 0.7 grain 1.5 line RMSE
10.24 / 8.65 / 8.42 → 10.10 / 8.50 / 8.33 → 10.09 / 8.49 / 8.32 (S 0.8 / 1.6 / 2.4), grain gain 1.055 / 1.141 / 1.201 →
1.056 / 1.143 / 1.205 → 1.058 / 1.148 / 1.212; σ 1.0 grain 1.5 17.53 / 16.19 / 15.33 → 17.42 / 16.02 / 15.14 → 17.41 /
15.99 / 15.12; grain 4 −0.02 to −0.07 codes; impulse gain identical in every case. Supported lines recovered, impulses
not amplified, grain gain +0.001 to +0.011. Next (S1c): line support scaled by the slope-overlap confidence, to keep it
off lines the evidence reads as already sharp (where centres overshoot the reference).

S1c (X_PEAKCONF: line support × slope-overlap confidence; ps200npc, `claude_p21_sets_ps200npc.json`), B vs P20 at
matched g_mid: splat_dev LPIPS −1.87 / −1.96 / −2.40 / −2.10%, oor +1.9 / +2.0 / +0.9 / +0.4%; bsds_val −0.32 / −0.22%,
oor +2.1 / +1.5%; dev −0.14 / −0.16%, oor +0.4 / +0.1%; gameir_train +0.16 / +0.17 / +0.14%, oor +0.2 / +0.2 / +0.1%.
Within ±0.2% of ps200np everywhere: the lines whose centres overshoot are read as blurred, so confidence cannot
separate them.

## S1 decision: line support not promoted (documented trade-off)

Every form tested (ps100–400, with / without peak headroom, confidence-gated) recovers supported thin lines under
grain without amplifying impulses (thin probe), lowers detail RMSE on every set and LPIPS / DISTS on splat_dev (−1.6
to −2.6%), bsds_val, dev and srgd_test, and is neutral on fh6_dev and qrisp_train. Against it: LPIPS +0.12 to +0.19% on
gameir_train (every form), and overshoot vs the reference +0.1 to +2.6% on splat_dev, bsds_val, dev and gameir_train,
which sits 90–98% on line centres restored past the reference (peak-pixel RMSE +0.2 to +3.5% at equal Strength, +1.4%
at matched intensity on splat_dev, with flanks and edges −1.0 to −1.4%). CLAUDE.md requires overshoot at or below the
current level, and the gain is concentrated in one domain (Gaussian-splat renders). Overshoot scales with the gain
(ps100np keeps ~75% of both), so no tested setting removes it. Kept as switches in `bench/experimental/AcuityP21x.fx`
for a future cycle. Owner delegated the call (2026-12-09); decision: **not shipped**. The gain lies outside
Acuity's target domain (splat renders, photographs); on game content it is neutral (fh6_dev, qrisp_train) or worse
(gameir_train), and the overshoot rule is broken at every tested setting.

## P21 cycle outcome (2026-12-09): P20 retained

No P21 candidate demonstrated an overall quality gain over P20 without a regression the project rules disallow:
- temporal (T1–T6): growth-rule alternatives trade flicker for LPIPS; confidence-targeted stabilisation helps still
  views only by giving back trail reduction; not adopted;
- signal discrimination (D1, A5, A7, A8): diagonal confidence worse on 4 of 6 sets; min noise estimator and green cue
  kept on evidence; confidence anisotropy (A5) documented, no accepted fix;
- frequency (F1, F2, angular): kernel refit and isotropic peak term negligible;
- colour (A4): chroma leak too small to justify joint limiting;
- peak-aware grain protection (S1): above, trade-off;
- efficiency (E1): `X_TDSKIP` bit-exact and 0.2–5.4% faster (34 of 36 cells), ready to ship with any future quality
  change; speed alone does not promote P21 (goal).
Not reached this cycle (FPS sweep done afterwards, A6b): HDR10 / HLG / scRGB validation of new
terms (none shipped), shock-curvature confidence, FP16 packing bounds, Lite / workgroup studies. Production
`Acuity.fx` is unchanged (P20 `c9ff4cc8…`); `bench/experimental/AcuityP21x.fx` holds every switch (defaults = P20,
pixel path ≤ 6e-7 float from P20 after the S1np restructuring; compute and temporal exact).

## A6b Frame-rate sweep on real still segments

`_p21_temporal.py` with `P21_MS` (same QRISP TAAU frames; the per-frame history weight follows the frame time, as in a
game running at that rate; camera motion per frame is not modelled, so still segments only): `claude_p21_temporal_still_ms33.3.json`,
`_ms8.33.json`, `_ms4.17.json` (60 fps = t1). P20 T vs P20 spatial at g_mid 1.10 / 1.15 / 1.25:

| fps | amplification | LPIPS | bias S 0.8 / 1.5 |
|---|---|---|---|
| 30 | −5.8 / −8.4 / −10.6% | +0.13 / +0.08 / 0.00% | +2.8 / +2.5% |
| 60 | −8.4 / −11.8 / −14.9% | +0.18 / +0.06 / −0.10% | +5.0 / +4.3% |
| 120 | −10.7 / −14.8 / −18.0% | +0.32 / +0.07 / −0.27% | +7.6 / +6.3% |
| 240 | −12.4 / −17.0 / −20.1% | +0.64 / +0.29 / −0.37% | +9.9 / +8.1% |

Stabilisation works at every rate and strengthens with frame rate (the half-life is in ms, so more frames are
averaged). The equal-Strength bias doubles from 30 to 240 fps (A6's toy model predicted the direction, not the size).
Recorded as WEAKNESSES W29; no fix adopted (T1: every growth-rule correction costs LPIPS).

## G1 Shock step: continuous curvature confidence (ceiling test; not pursued)

The shock step picks its side from the sign of the second derivative along the gradient (`lnn < 0` stored as +2 on
the pre-pass frame length); a continuous confidence would only change pixels near zero curvature (edge midpoints),
a subset of what the step does. Ceiling: the step removed entirely (`X_SHOCK0`, `claude_p21_sets_shock0.json`), B vs
P20 at matched g_mid: dev LPIPS −0.36%, DISTS −1.24%, detail +0.033, oor +1.4% (g 1.25); fh6_dev +0.63%, +0.80%,
detail +0.106, oor +1.0%; splat_dev, gameir_train, qrisp_train within ±0.09% (oor ≤ +0.1%). The step helps the game
set where it acts (fh6) and controls overshoot on both; its LPIPS / DISTS cost on dev photographs comes with lower
overshoot. The whole step moves LPIPS by at most 0.6% on 2 of 5 sets in opposite directions, so a side-confidence
refinement (acting on a fraction of its pixels, direction unknown) has no measurable headroom to justify a new
pre-pass channel. Kept as is.

## G2 Packed FP16 coherence / shock flag (audit; no defect)

Pre-pass `AcuityGradientTex` is RGBA16F; zw = (coherence + 2·flag)·(cos 2a, sin 2a), read with a point sampler only
(the linear sampler reads x / y). numpy float16 round trip, 2·10^6 uniform samples of coherence, angle and flag:
flag errors 0; coherence error max 0.00034 (flag 0) / 0.00137 (flag 1), coherence² max 0.0026, so the shock blend
weight (0.5·coherence²) moves by ≤ 0.0013; normal angle error max 0.028° (coherence > 0.05). The +2 flag costs about
2 bits of coherence precision, three orders of magnitude below any measured effect. No change.

## D2–D4 Orientation-selective slope-overlap confidence (A5 follow-up)

D1 averaged the diagonal triplets into every pixel's evidence. D2 (`X_DIAGRATIO 2`) instead takes the orientation family
(axis or diagonal, 18 triplets each over the 3×3 block) that reads the block as smoother; D3 the sharper-reading one.
Pixel path first (`claude_p21_sets_dr2.json`, `_dr2b.json`, `_dr3.json`), B vs P20 at matched g_mid:

| set | D2 LPIPS | D2 DISTS | D2 oor |
|---|---|---|---|
| fh6_dev (1.25) | −0.15% | −0.33% | −0.2% |
| gameir_train (1.25 / 1.35 / 1.45) | −0.12 / −0.14 / −0.14% | −0.23 / −0.27 / −0.24% | +0.1% |
| qrisp_train (1.15 / 1.25 / 1.35) | −0.20 / −0.35 / −0.38% | −0.17 / +0.10 / +0.05% | +0.3 / +0.5 / +0.5% |
| srgd_test (1.15 / 1.25 / 1.35) | −0.02 / −0.05 / −0.09% | −0.05 / −0.05 / −0.06% | 0 |
| dev (1.25 / 1.35) | +0.06 / −0.09% | +0.17 / −0.26% | +0.5 / +0.3% |
| splat_dev (1.15–1.45) | +0.14 / +0.26 / +0.18 / +0.11% | +0.06 to +0.19% | +0.1 / +0.1 / +0.1 / +0.2% |
| bsds_val (1.15 / 1.25) | +0.40 / +0.36% | +0.39 / +0.35% | +2.2 / +2.1% |

Detail RMSE lower on fh6, gameir, srgd. D2 is the first candidate that improves all four game / real-time render
sets; it costs photographs (bsds_val) and splat renders, and raises overshoot on 5 of 7 sets. D3: gameir_train −2.93 /
−3.72% LPIPS (2 matched points only), oor −4.6%, but qrisp_train +0.43 / +0.99% LPIPS, DISTS +1.24 / +1.71%, fh6 DISTS
+0.15%: inconsistent across game sets, rejected (run stopped before dev / splat). Angular probe (`claude_p21_angular_dr2.json`):
D2 = P20 to 0.01 codes (synthetic blur saturates the confidence). D2 ported to the compute path (per-texel diagonal
slope pair in a second shared array, same 3×3 sum). D4 (half way to D2) screens whether the game gain survives with
less overshoot.
D2 thin probe (`claude_p21_thin_dr2.json`): line RMSE −0.00 to −0.06 codes, but grain gain +0.002 to +0.022 and impulse
gain +0.001 to +0.020 (e.g. σ 0.7 grain 1.5 S 2.4: 1.201 → 1.220; σ 1.0 clean impulses S 1.6: 1.036 → 1.056). The max of
two noisy ratio estimates is biased upward on noise, which explains D2's overshoot and grain gain; D4 (half of D2) has
the same bias and was cancelled. D5 (`X_DIAGRATIO 5`): evidence = lerp(axis, diagonal, coherence × |sin 2a|) from the
pre-pass structure tensor, so noise (low coherence) and axis-aligned structure keep P20's evidence.
D2 compute port (`claude_p21_consistency_dr2.json`): compute vs pixel max 0.028–0.043 codes in spaces 1–4, identical to
P20's own; temporal Stability 0 vs compute identical to P20's. D2 temporal default vs P20 T, matched g_mid 1.10 / 1.15 /
1.25: still (3, `claude_p21_temporal_still_dr2.json`) LPIPS −0.14 / −0.34 / −0.62%, DISTS −0.27 / −0.42 / −0.38%, amp
+0.05 / +0.14 / +0.24%; moving (12, `claude_p21_temporal_moving_dr2.json`) LPIPS −0.06 / −0.10 / −0.17%, DISTS −0.15 /
−0.18 / −0.15%, amp −0.08 to −0.10%; equal-Strength intensity +1.0% (moving). The QRISP TAAU content gains on both.
D5 (orientation-weighted, `claude_p21_thin_dr5.json`, `claude_p21_sets_dr5.json` partial): grain gain lower than P20
(e.g. 1.201 → 1.154) but blurred lines restored worse (σ 0.7 clean S 1.6 line RMSE 6.82 → 8.19 codes): on a coherent
45° structure the diagonal triplets read the full frequency across it and lower the confidence, while P20's thresholds
are calibrated on the axis reading. Sets: fh6_dev −0.01%; gameir_train LPIPS −0.56 / −0.64 / −0.95%, DISTS +0.22 / +0.50
/ +0.68%, oor −1.7 to −2.1%; qrisp_train +0.20 / +0.40% LPIPS, DISTS +0.46 / +0.60%. Rejected (run stopped). D6: D2
with a selection margin (diagonal family only when its ratio exceeds the axis ratio by X_DIAGMARGIN %; 15 and 30),
since the two readings of noise differ little; thin probe first.
D6 thin probe (`claude_p21_thin_dr6.json`; P20 / D2 / D6 margin 15 / margin 30): impulse gain σ 1.0 clean S 1.6 1.036 /
1.056 / 1.054 / 1.053, σ 0.7 grain 1.5 S 2.4 1.025 / 1.033 / 1.033 / 1.032; grain gain σ 1.0 grain 1.5 S 2.4 1.028 /
1.050 / 1.048 / 1.041; line RMSE gains of D2 vanish with the margin (σ 0.7 grain 1.5 S 1.6: 8.65 / 8.59 / 8.64 / 8.65).
The margin barely moves the impulse gain: an isolated impulse reads clearly smoother to the diagonal family than to
the axis family, so any rule that prefers the smoother family raises confidence on impulses.

**D decision: orientation-selective confidence rejected.** D2 is the only candidate that improved all four game /
real-time sets (pixel path and temporal default, still and moving: LPIPS −0.06 to −0.62%, DISTS −0.15 to −0.42%), but
it amplifies impulses (+0.4 to +2.0 points of gain) and grain (up to +2.2 points), raises overshoot on 5 of 7 sets
(bsds_val +2.2%) and costs photographs and splat renders. The goal requires peak recovery without impulse
amplification and CLAUDE.md requires noise gain and overshoot at or below the current level. D5 (orientation-weighted)
and D6 (margin) remove the benefit with or without the bias. A5's anisotropy stays documented: P20's thresholds are
calibrated on the axis reading, and correcting the reading on diagonals removes gain blurred diagonal lines need.

D7 (D2 except at strict 3×3 extrema, which keep the axis family; `claude_p21_thin_dr7.json`, `claude_p21_sets_dr7.json`):
impulse gain = P20 within 0.001 in every probe case (D2: up to +0.020); grain gain still +0.001 to +0.017 (σ 0.7
grain 1.5 S 2.4: 1.201 → 1.214); line RMSE gains kept (−0.01 to −0.04 codes). Sets vs P20, matched g_mid: fh6_dev
−0.09% LPIPS, −0.19% DISTS, oor −0.1%; gameir_train −0.12 / −0.14 / −0.14%, DISTS −0.23 / −0.26 / −0.23%, oor +0.1%;
qrisp_train −0.16 / −0.23 / −0.22%, DISTS −0.20 / −0.04 / −0.10%, oor +0.3 / +0.6 / +0.6%; srgd_test −0.02 / −0.05 /
−0.08%, oor 0; bsds_val +0.51 / +0.40%, DISTS +0.56 / +0.42%, oor +0.9 / +1.2%; dev +0.09 / 0.00%, DISTS +0.26 / −0.08%,
oor +0.4%; splat_dev +0.12 to +0.26%, DISTS +0.08 to +0.23%, oor 0 to +0.1%. **Rejected:** the impulse guard works, but
the game-set gains (−0.02 to −0.23% LPIPS) are smaller than the losses on photographs, dev and splat renders (up to
+0.51%), and grain gain and overshoot still rise (CLAUDE.md). The orientation-confidence line (D1–D7) is closed.

## P21 cycle 2 (2026-12-09, revised direction: jointly calibrated estimators, acceptance, new mechanisms)

**T7 frame-rate-consistent growth (`X_GMODE 3`, rejected).** The asymmetric rule settles near an expectile of the
per-frame corrections fixed by the ratio of up and down step sizes; P20's up step is 1 at every rate while the down
step shrinks with the frame time, hence W29. T7 keeps the 60 fps (gr60) or 30 fps (gr30) ratio. 240 fps still segments
(`claude_p21_temporal_still_gr_ms4.17.json`, vs P20 T at 240 fps, g_mid 1.10 / 1.15 / 1.25): gr60 bias +9.9 → +1.0%
(S 0.8), amp −1.8 / −2.7 / −4.4%, LPIPS **+1.17 / +1.76 / +2.31%**, DISTS +0.18 / +0.18 / −0.18%; gr30 worse (LPIPS up
to +3.4%). Real TAAU noise is correlated, so the expectile model over-corrects, and slowing growth delays the detail
TAAU resolves over several frames (the same LPIPS cost as T1). The 120 fps and gr30-at-60 fps runs were stopped (the
verdict could not change). W29's bias is the by-product of following TAAU convergence; no fix that slows growth is
acceptable.

**C1 jointly calibrated rotation-consistent confidence (`_p21_rcal.py`, `claude_p21_rcal_d1.json`).** On gameir_train,
qrisp_train and dev (8 images each, TV-weighted), the D1 estimator (axis + diagonal triplets) read with P20's mapping
lowers the mean confidence from 0.703 to 0.607: D1's earlier screen confounded the estimator with a confidence-budget
cut. Quantile matching of the confidence-0 and confidence-1 shares (8.8% / 58.9%) gives RATIO 0.1939, TRANSITION
0.2811 (mean confidence 0.689). Variant c1 screened on 8 sets (`claude_p21_sets_c1.json`).
c1 vs P20 (matched g_mid; LPIPS / DISTS / oor): gameir_train −0.85 / −1.10 / −1.42%, DISTS −0.11 / +0.01 / +0.25%, oor
−1.2 to −1.5%; qrisp_train −0.13 / −0.31 / −0.45%, DISTS −0.13 / +0.16 / +0.14%, oor +0.2 to +0.5%; fh6_dev −0.24%,
−0.38%, −0.3%; srgd_test −0.04 / −0.01 / +0.20%, DISTS +0.08 to +0.19%, oor 0; qrisp_train2 (unused before) −0.36 /
−0.46 / −0.51%, DISTS −0.33 / −0.28 / −0.12%, oor +0.4 / +0.7 / +1.0%, detail RMSE +0.03 to +0.09; dev +0.28 / +0.02%,
DISTS +0.94 / +0.78%, oor −0.8 / −1.1%; splat_dev +0.18 to +0.22%, DISTS +0.39 to +0.92%, oor −0.7 to −1.3%; bsds_val
**+2.42 / +1.46%**, DISTS +2.58 / +2.38%, oor −4.0 / −4.6%. Calibration removes most of D1's losses on game / real-time
content (best LPIPS of any P21 confidence candidate on gameir and both QRISP sets) but photographs lose 1.5–2.4% and
QRISP overshoot rises. **Not adopted.** Reading: lowering the confidence of oblique structure helps where oblique edges
carry aliasing (game renders, Lanczos upscales) and hurts where they are genuine (photographs; P20's mapping was fitted
on BSDS). A global estimator cannot tell the two apart; a direct staircase (aliasing) cue is tested next (C2).

**T8 coherent-motion signature for history acceptance (`X_MOTION`, compute / temporal path).** P20's acceptance test
compares luma magnitudes with a contrast tolerance; a subpixel pan changes the luma by about v·∇L, below that tolerance
on most structure, so the previous correction is kept and trails. T8 estimates a regularised least-squares
(Lucas–Kanade) velocity from the temporal differences and spatial gradients at the centre and the 1 px cross (values
already loaded for the match; no fetches) and scales the match by saturate(1 − (|v| − v0) / v1): mo v0 0.05 / v1 0.15
px per frame, mo2 0.03 / 0.10. Ghost harness (`claude_p21_ghost_mo.json`, vs P20 T; mean / p99 codes): subpixel pan
(0.25 px / frame) fh6 S 0.8 0.129 / 2.34 → mo 0.041 / 1.10 → mo2 0.030 / 0.86, S 2.0 0.143 / 2.92 → 0.044 / 1.22 →
0.032 / 0.86; dawnwalker likewise; scene-cut max 0.4–0.8 → 0.0–0.1; disocclusion unchanged (0.014–0.019 / 0.27–0.42).
Still-segment shimmer and LPIPS next (the risk: residual TAA jitter read as motion).

**C3 rotation-consistent ratio by fitted family weights (`X_DIAGRATIO 8`).** Fit on sinusoids (0.10–0.22 c/px) and
blurred periodic edges (σ 0.8–2.5): the diagonal family reads axis-aligned structure exactly (step 1 px across) and 45°
structure at √2, so the weight that reproduces the 0° ratio is 0.97 / 0.89 / 0.74 / 0.54 / 0.46 at 5 / 20 / 30 / 40 /
45° (≈ 1 − 0.54 sin⁴2a; worst rotation error 0.17 → 0.03, axis-only reading vs fitted blend). D1's equal weight is
right only at 45° and applied to noise too (on BSDS train it raised noise confidence once recalibrated: c1 noise
0.494 vs P20 0.457, the likely source of its photo loss). C3 scales the weight by the pre-pass coherence, so noise and
incoherent texture keep P20's ratio and no recalibration is needed. Angular, thin and 8-set screens queued.
T8 still segments (`claude_p21_temporal_still_mo.json`, vs P20 T, g_mid 1.10 / 1.15 / 1.25): mo amp +3.4 / +5.2 / +7.0%,
LPIPS +0.12 / +0.25 / +0.36%; mo2 amp +5.5 / +8.3 / +10.8%, LPIPS +0.02 / +0.14 / +0.26%. The velocity test fires on
TAAU reconstruction flicker and gives back 40–60% of the still-view stabilisation. **mo, mo2 rejected.** T8b (mo3,
mo4) counts motion only where one shift explains the temporal change (explained share of |t|²).

C3 results (`claude_p21_angular_c3.json`, `claude_p21_thin_c3.json`, `claude_p21_sets_c3.json` partial): angular spread
falls (upscaled input f 0.25 S 1.6: 1.418 → 1.267; Gaussian σ 0.8: 1.177 → 1.071) with lower oblique recovery; thin
lines RMSE +0.06 to +0.80 codes (less oblique gain), grain gain equal or lower, impulses ±0.004. Sets vs P20: gameir_train
−0.64 / −0.68 / −0.97% LPIPS, DISTS −0.30 / +0.10 / +0.46%, oor −1.7 to −2.0%; qrisp_train −0.01 / +0.08%, DISTS
+0.28 / +0.63%; bsds_val **+4.37 / +2.60%**, DISTS +3.99 / +4.15%, oor −13.7 / −14.6%. **Rejected** (run stopped).
Reading across D1, c1, C3: photographs want P20's higher confidence on oblique coherent structure, so the axis-only
estimator's anisotropy acts, on BSDS, as a useful edge-vs-texture separation (oblique coherent edges read smoother
than isotropic noise / texture of the same frequency). A rotation-consistent estimator removes it; the separation
would have to come from coherence explicitly (a ratio threshold that falls with coherence, for every orientation).
T8b (`claude_p21_temporal_still_mo3.json`, `claude_p21_ghost_mo3.json`; mo3 = mo + explained-share gate 0.6–0.9, mo4 =
v0 0.08 / v1 0.12, gate 0.7–0.9). Still segments vs P20 T (g_mid 1.10 / 1.15 / 1.25): mo3 amp +1.4 / +2.0 / +2.4%, LPIPS
−0.02 / −0.01 / +0.01%, DISTS +0.11 / +0.18 / +0.24%; mo4 amp +1.0 / +1.4 / +1.8%, LPIPS ≈ 0, DISTS +0.11 / +0.16 /
+0.24%; bias +4.4 / +4.6% (P20 T +5.0%). Pan trails (mean / p99): fh6 S 0.8 0.129 / 2.34 → mo3 0.072 / 1.48, mo4 0.078 /
1.58; dawnwalker S 0.8 0.145 / 2.12 → 0.062 / 1.14, 0.074 / 1.33 (S 2.0 alike); disocclusion identical; scene-cut max
≤ P20. The gate keeps about 80% of the still-view stabilisation and half of T8's trail reduction. Moving segments next.

**C4 coherence-aware threshold (`X_DIAGRATIO 8`, `X_COHR 13`; `claude_p21_sets_c4.json`).** C3's rotation-consistent
ratio plus 0.13 × coherence (the 45° drop C3 introduced), so coherent structure of every orientation reads like P20's
oblique edges and incoherent texture / noise keeps P20's ratio. vs P20, matched g_mid (LPIPS / DISTS / detail RMSE /
oor): bsds_val g 1.25 −0.02% / −0.35% / −0.105 / **+10.6%**; gameir_train −0.39 / −0.50 / −0.58%, DISTS −0.42 / −0.50
/ −0.56%, detail −0.02 to −0.07, oor 0; qrisp_train −0.46 / −0.90 / −1.06%, DISTS −0.76 / −0.53 / −0.92%, oor +1.3 /
+2.1 / +1.9%; dev +0.24 / −0.79%, DISTS −0.52 / −2.69%, oor +1.8 / +0.7%; fh6_dev −0.18%, −0.49%, oor −0.1%; srgd_test
−0.08 / −0.34 / −0.65%, DISTS −0.35 / −0.58 / −0.59%, oor 0; qrisp_train2 −0.53 / −0.62 / −0.52%, DISTS −0.65 / −0.52
/ −0.60%, oor +0.9 / +1.8 / +1.6%; splat_dev −0.48 / +0.01 / −0.84 / −1.19%, DISTS −1.21 to −2.11%, oor +0.1 to +0.6%.
**The first P21 confidence candidate that improves DISTS on all 8 sets and LPIPS on 7 (dev g 1.25 +0.24%)**, with
lower detail RMSE on most. Overshoot rises: BSDS +10.6%, QRISP +0.9 to +2.1%, dev +0.7 to +1.8%. Not adoptable under
the overshoot rule as is; the extra overshoot is being located (`_p21_oorloc.py`) for a structure-aware limit.
T8b moving segments (`claude_p21_temporal_moving_mo3.json`, 12 QRISP camera-motion segments, vs P20 T): mo3 / mo4 amp
+0.10 to +0.21%, LPIPS −0.01 to −0.02%, DISTS +0.02 to +0.06%, bias +0.26 / +0.28% (P20 T +0.36%). **T8 not adopted:**
the trail reduction is real on the synthetic subpixel pan (about half), but real camera motion shows no gain (P20's
magnitude test already rejects most real motion, which is rarely a pure slow pan on textured structure) and still views
lose 1.4–2.4% of stabilisation with DISTS +0.1–0.2%. Kept as `X_MOTION` / `X_MEXPL` for a future acceptance redesign.
C4 overshoot location (`claude_p21_oorloc_c4.json`, equal Strength 1.6; extra out-of-range excess share by class):
bsds_val peak centres 63% / flanks 29% / edges 7% (pixel shares 33 / 55 / 9%); dev 51 / 36 / 12%; qrisp_train 27 / 35 /
29%. P20's peak allowance (headroom past the 3×3 range on thin peaks) is proportional to the confidence, so raising the
confidence of coherent structure also widened the allowance. **C5** (`X_ALLOWAX`): the gain uses C4's confidence, the
peak allowance keeps P20's axis-only confidence (overshoot control stays at its calibration). Defaults compile in all
tiers (Fast 0/1/2 × temporal 0/1). Screened on 8 sets (`claude_p21_sets_c5.json`).
C5 (`claude_p21_sets_c5.json`, partial): bsds_val g 1.25 LPIPS +1.15%, DISTS +0.93%, oor +1.9% (C4 +10.6%); qrisp_train
LPIPS −0.35 / −0.58 / −0.43%, DISTS −0.71 / −0.52 / −0.63%, oor +1.0 / +1.5 / +1.2%; dev +0.59 / +0.71%, DISTS +0.67 /
+0.75%, oor +1.0 / +1.1%. **Rejected** (run stopped): C4's photo / dev gain came from the wider thin-peak allowance
that also caused most of its overshoot, and the remaining gain allocation still adds ~1–2% overshoot on edges and flanks.
At matched overshoot (`_p21_isoor.py claude_p21_sets_c4.json`), C4 still beats P20 on gameir_train (−0.25 to −0.57%
LPIPS, −0.35 to −0.56% DISTS), fh6_dev, srgd_test and splat_dev, is worse on QRISP at low Strength (LPIPS +1 to +3%),
and on bsds_val / dev the comparison is dominated by a lower g_mid (not a fair read). C6 / C7: C4's allocation with the
threshold raised by 0.065 / 0.13 (confidence lowered on incoherent texture / noise instead of raised on coherent
structure, so the peak allowance of coherent structure stays near P20's).
C6 (`claude_p21_sets_c6.json`, partial): bsds_val LPIPS +2.56 / +1.29%, DISTS +3.03 / +3.08%, oor −10.2 / −11.2%;
qrisp_train LPIPS −0.01 / −0.11 / −0.20%, DISTS +0.06 / +0.46 / +0.59%, oor +0.3 / +0.4 / +0.2%. Raising the threshold
by 0.065 removes C4's QRISP gain while QRISP overshoot stays above P20, and swings BSDS from +10.6% overshoot / neutral
LPIPS to −11% / +1.3–2.6%. Run stopped; C7 (+0.13) not run (further along the same direction).

**C line decision (C1–C6): no confidence candidate adopted.** Joint calibration answered the question the user raised:
D1's rejection was partly a calibration artefact (budget −0.10), and the scale-matched estimator (C3) is rotation
consistent to 0.03 on sinusoids and edges. But on real content every estimator / threshold pair traces one frontier:
more confidence on coherent structure gives better LPIPS / DISTS (C4: DISTS better on all 8 sets) together with more
overshoot (peak allowance and edge gain), less gives the reverse (C3, C5, C6). No point found dominates P20 on
perceptual error and overshoot at once on both game and photo sets. Recorded in WEAKNESSES (W30).

**L1 supported-peak ceiling from a blurred-line model (`X_PEAKMODEL`).** Across a thin line blurred by a Gaussian σ,
the centre and 1 px heights over the 2 px background satisfy h1 / h0 = exp(−1 / 2σ²), and a sharp render concentrates
the line's area h0·√(2π)·σ into about one pixel, so the centre needs at most h0·(√(2π)·σ − 1) of headroom (σ 0.8:
1.0·h0; σ 0.5: 0.25·h0; exact for a sampled Gaussian-blurred 1 px line). L1 caps P20's peak allowance (confidence ×
|far| × gate) at that ceiling, on the axis profile across the line. Tested on P20 (pm) and with C4 (c4pm): thin probe
and 8 sets queued.
L1 thin probe (`claude_p21_thin_pm.json`; P20 / pm / C4 / c4pm): line RMSE and peak recovery unchanged by L1 (e.g. σ 0.7
clean S 1.6: 6.82 / 6.83 / 6.48 / 6.48 codes), impulse gain lower (σ 1.0 clean S 2.4: 1.039 / 1.030 / 1.078 / 1.051;
σ 0.7 clean S 2.4: 1.036 / 1.028 / 1.057 / 1.043). L1 tells blurred lines (wide profile, ceiling ≈ h0) from impulses
(h1 ≈ 0, ceiling ≈ 0) as designed; it also exposed that C4 raised impulse gain (up to +0.039), which L1 halves.
c4pm sets (`claude_p21_sets_c4pm.json`, vs P20; LPIPS / DISTS / oor): bsds_val g 1.25 −0.31% / −0.51% / **+8.6%**;
qrisp_train −0.45 / −0.90 / −1.08%, DISTS −0.73 / −0.54 / −0.98%, oor +1.2 / +1.8 / +1.6%; dev +0.19 / −0.86%, DISTS
−0.55 / −2.71%, oor +1.6 / +0.5%; gameir_train −0.39 / −0.50 / −0.58%, DISTS −0.41 / −0.49 / −0.55%, oor 0; fh6_dev
−0.19%, −0.48%, −0.1%; srgd_test −0.08 / −0.34 / −0.66%, DISTS −0.35 / −0.59 / −0.62%, oor 0; qrisp_train2 −0.52 /
−0.58 / −0.47%, DISTS −0.63 / −0.48 / −0.54%, oor +0.8 / +1.6 / +1.3%; splat_dev −0.04 to −1.26%, DISTS −1.23 to −2.14%,
oor −0.1 to +0.5%. Slightly better than C4 everywhere, overshoot only slightly lower: the 1 px-line ceiling is looser
than the allowance on most photo lines (real lines have width), so it rarely binds. c4pm50 (half ceiling) queued.
**L1 alone on P20 (pm; `claude_p21_sets_pm.json`, vs P20, matched g_mid; LPIPS / DISTS / detail RMSE / oor):** bsds_val
−0.08 / −0.20%, −0.02 / −0.08%, −0.002 / −0.008, **−0.9 / −1.0%**; splat_dev −0.02 / −0.04 / −0.05 / −0.07%, DISTS −0.01
to −0.04%, detail −0.002 to −0.015, oor 0 / −0.1%; dev −0.02%, −0.02%, −0.010, −0.1%; qrisp_train +0.01 / 0.00 / −0.01%,
DISTS +0.01 to −0.05%, detail −0.001 to −0.008, oor 0 to −0.1%; qrisp_train2 +0.01 / +0.02 / +0.03%, DISTS +0.01 /
+0.02 / +0.02%, detail −0.002 to −0.007, oor 0 / −0.1%; gameir_train, fh6_dev, srgd_test within ±0.01% (detail −0.000
to −0.002). Detail RMSE lower and overshoot equal or lower on all 8 sets; LPIPS / DISTS better on photographs and splat
renders, neutral (|Δ| ≤ 0.03%) on game / real-time sets; impulse gain below P20 (thin probe). **L1 is the first P21
cycle-2 candidate with no regression on any measured axis**; temporal path, HUD and HDR checks follow.
c4pm50 (C4 + L1 at half ceiling; `claude_p21_sets_c4pm50.json`; LPIPS / DISTS / oor vs P20): bsds_val g 1.25 −0.54% /
−0.47% / **+6.5%**; qrisp_train −0.42 / −0.81 / −0.94%, DISTS −0.69 / −0.44 / −0.69%, oor +1.0 / +1.4 / +1.0%; dev +0.17 /
−0.78%, DISTS −0.46 / −2.25%, oor +1.3 / +0.2%; gameir_train −0.41 / −0.58 / −0.71%, DISTS −0.45 / −0.59 / −0.61%, oor
−0.1 / −0.2%; fh6_dev −0.19%, −0.47%, −0.1%; srgd_test −0.08 / −0.33 / −0.57%, DISTS −0.35 / −0.58%, oor 0 / −0.1%;
qrisp_train2 −0.50 / −0.53 / −0.38%, DISTS −0.60 / −0.40 / −0.33%, oor +0.7 / +1.2 / +0.9%; splat_dev −0.13 to −1.37%,
DISTS −1.23 to −1.97%, oor −0.5 to +0.1%. A tighter ceiling improves LPIPS and lowers overshoot together (BSDS: C4 +10.6%
→ c4pm +8.6% → c4pm50 +6.5%, LPIPS −0.02 → −0.31 → −0.54%), but QRISP / dev / BSDS overshoot stays above P20 (edge and
flank gain of C4). c4h (half the coherence shift, quarter ceiling) queued.
L1 (pm) validation: HUD over dev backgrounds (`_p21_hud.py`, `claude_p21_hud_pm.json`; change over HUD pixels at matched
scene g_mid 1.15 / 1.25, codes): P20 rms 10.55 / 17.02, p99 43.5 / 70.7, max 84.0 / 125.1; pm 10.55 / 17.03, 43.5 / 70.7,
84.0 / 125.2 (equal). Temporal default (compute path), vs P20 T: still segments LPIPS +0.00 / +0.01 / +0.02%, DISTS
≤ +0.02%, amp 0; moving segments LPIPS −0.00%, DISTS ≤ +0.01%, amp +0.02 to +0.05%; intensity bias unchanged. HDR
(`_p20_hdr.py`, `claude_p21_hdr_pm.json`, scRGB / PQ / HLG on 5 sets, S 0.8 / 1.6): LPIPS within ±0.00006 of P20.
c4h (coherence shift 0.07, quarter ceiling; `claude_p21_sets_c4h.json`, partial): bsds_val LPIPS +1.54 / +0.27%, DISTS
+1.66 / +2.05%, oor −4.7 / −10.3%; qrisp_train LPIPS −0.10 / +0.12%, DISTS −0.12 / +0.37%, oor −0.1 / −0.5%. Run stopped:
halving the shift removes the QRISP gain and BSDS loses perceptually; the BSDS / QRISP response to the oblique-structure
confidence is steep on both sides of P20. c4m (shift 0.10, half ceiling) brackets the point of equal overshoot.
c4m (shift 0.10, half ceiling; `claude_p21_sets_c4m.json`; LPIPS / DISTS / oor vs P20): bsds_val g 1.25 −0.09% / +0.32%
/ +1.9%; qrisp_train −0.29 / −0.62 / −0.75%, DISTS −0.48 / −0.20 / −0.37%, oor +0.7 / +1.0 / +0.5%; dev +0.12 / −0.58%,
DISTS −0.14 / −1.28%, oor +0.6 / −0.3%; qrisp_train2 −0.42 / −0.44 / −0.35%, DISTS −0.46 / −0.32 / −0.21%, oor +0.5 /
+0.9 / +0.6%; gameir_train −0.43 / −0.59 / −0.78%, DISTS −0.40 / −0.44 / −0.43%, oor −0.4 to −0.6%; fh6_dev −0.21%,
−0.44%, −0.2%; srgd_test −0.07 / −0.23 / −0.34%, DISTS −0.22 / −0.37 / −0.36%, oor ≤ 0; splat_dev −0.05 to −0.83%, DISTS
−0.53 to −0.78%, oor −0.4 to −0.9%. Absolute oor change (mean excess, codes): qrisp +0.004 to +0.009, bsds +0.026, dev
+0.012 / −0.008, others −0.0004 to −0.052. The best balance so far; overshoot still slightly above P20 on QRISP, BSDS
and dev. L2 (`X_COHMARGIN`, c4mL): the limiter's headroom past the local range reduced on coherent structure (× (1 −
0.6·coherence)), where C4 raises the gain. Thin probe (c4m, c4mL) and 8 sets queued.
Thin probe c4m / c4mL (`claude_p21_thin_c4m.json`): impulse gain on clean lines lower than P20 at S ≥ 1.6 (1.027–1.029
vs 1.032–1.039; L1), line RMSE within ±0.2 codes, but grain gain rises (σ 0.7, grain 1.5: 1.141 → 1.177, 1.201 → 1.249;
σ 1.0: 0.997 → 1.025, 1.028 → 1.065). C4's shift reads coherent structure under grain as blur. C8 (`X_COHRSUP`, c4s):
the shift moved into the resolve and scaled by the grain support (shift only where the structure stands above the
regional noise floor). Thin probe and 8 sets queued after c4mL.
c4mL (L2, coherent-edge margin × (1 − 0.6·coherence); `claude_p21_sets_c4mL.json`, partial): qrisp_train LPIPS −0.32 /
−0.63 / −0.73%, oor +0.7 / +0.9 / +0.6% (as c4m); bsds_val LPIPS +1.56 / +0.50%, DISTS +1.09 / +0.91%, oor −1.1 / −1.6%.
Rejected, run stopped: the margin cut costs BSDS perceptual quality and does not touch QRISP's excess, so that excess is
not headroom past the local range on coherent edges.
Thin probe c4s (`claude_p21_thin_c4s.json`): grain gain 1.177 → 1.166, 1.249 → 1.235, 1.025 → 1.017, 1.065 → 1.054
(c4m → c4s; P20 1.141, 1.201, 0.997, 1.028): the grain-support gate removes about a quarter to a third of C4's grain
increase; lines and impulses as c4m. The rest comes from where the grain support is already near 1 (grain near the
lines) or from the C3 diagonal mixing itself. 8 sets running.
c4s (C8; `claude_p21_sets_c4s.json`; LPIPS / DISTS / oor vs P20): qrisp_train −0.29 / −0.61 / −0.74%, DISTS −0.48 / −0.19
/ −0.37%, oor +0.7 / +1.0 / +0.5%; bsds_val g 1.25 −0.04%, +0.49%, +0.7%; dev +0.16 / −0.50%, DISTS −0.06 / −1.06%, oor
+0.3 / −0.5%; qrisp_train2 −0.41 / −0.43 / −0.35%, DISTS −0.45 / −0.30 / −0.19%, oor +0.5 / +0.9 / +0.6%; gameir_train
−0.46 / −0.62 / −0.81%, oor −0.5 to −0.7%; fh6_dev −0.21%, −0.43%, −0.2%; srgd_test −0.07 / −0.22 / −0.32%, oor ≤ 0;
splat_dev +0.01 / +0.22 / −0.16 / −0.33%, DISTS −0.18 to −0.30%, oor −0.6 to −1.3%. Against c4m: BSDS overshoot +1.9 →
+0.7% but BSDS DISTS +0.32 → +0.49% and splat's gain halves; QRISP unchanged (its excess is not grain). Overshoot
localisation of c4m on QRISP / dev queued.
Overshoot localisation, c4m vs P20 at S 1.6 (`claude_p21_oorloc_c4m.json`): share of the extra excess peak / flank /
edge / other: qrisp_train 24 / 35 / 30 / 11% (pixels 8 / 26 / 13 / 54%), qrisp_train2 29 / 43 / 22 / 6%, dev 50 / 36 / 13
/ 1%. Luma RMSE vs reference (codes, P20 → c4m): qrisp peak 14.42 → 14.36, flank 12.82 → 12.84, edge 22.20 → 22.27;
qrisp2 peak 14.08 → 14.06, flank 13.81 → 13.83, edge 17.83 → 17.89; dev peak 9.85 → 9.89, flank 9.33 → 9.38, edge 14.44
→ 14.59. C4 helps peaks on QRISP and costs edges and flanks everywhere. C9 (`X_COHRSUP=2`, c4p): the coherence shift
scaled by the 3×3 peak opening (as the peak allowance), so edge shoulders keep P20's confidence. Thin probe and 8 sets
queued.
Thin probe c4p (`claude_p21_thin_c4p.json`; P20 / c4m / c4p): clean-line RMSE σ 0.7 S 0.8 9.35 / 9.17 / 9.47, S 1.6 6.82
/ 6.75 / 6.97 (worse than P20: the line flanks lose the shift while C3's diagonal mix still lowers their ratio); grain
gain 1.141 / 1.177 / 1.159, 1.201 / 1.249 / 1.226, 0.997 / 1.025 / 1.014; impulses as c4m. 8 sets running.
c4p (C9; `claude_p21_sets_c4p.json`, partial): qrisp_train LPIPS +0.07 / −0.09 / −0.35%, DISTS +0.05 / +0.21 / −0.06%, oor
+0.1 / +0.1 / −0.2%. Run stopped: restricted to peaks, C4 keeps P20's overshoot and loses its QRISP gain.

**C-line conclusion (cycle 2).** C4's perceptual gain and its overshoot sit on the same pixels: coherent edges and line
flanks. Every way of removing the overshoot tried (weaker shift C4h, tighter ceiling, edge-margin cut L2, grain gate C8,
peak-only C9) removes the gain with it, and BSDS photos are steep on both sides. Under the rule that overshoot and noise
gain stay at or below P20, no C4 variant qualifies; c4m (best balance: LPIPS −0.2 to −0.8% on 6 of 8 sets, overshoot +0.5
to +1.9% on QRISP / BSDS / dev, grain gain up to +4%) is recorded as the trade-off point, not promoted. W30 stays open.
Thin probe pm50 (L1 at half ceiling, alone; `claude_p21_thin_pm50.json`; P20 / pm / pm50): impulse gain σ 1.0 clean S 1.6
1.036 / 1.029 / 1.019, S 2.4 1.039 / 1.030 / 1.019; σ 0.7 S 2.4 1.036 / 1.028 / 1.024; grain gain equal or lower
(σ 1.0 grain 1.5 S 2.4 1.028 / 1.028 / 1.022). Cost on the thinnest clean lines at high Strength: σ 0.7 RMSE S 1.6 6.82 /
6.83 / 6.90, S 2.4 6.34 / 6.34 / 6.51 codes; σ 1.0 and grainy lines within 0.02. 8 sets running.
pm50 (`claude_p21_sets_pm50.json`; LPIPS / DISTS / oor vs P20): bsds_val −0.08 / −0.43%, DISTS −0.02 / −0.09%, oor −1.6 /
−2.5%; qrisp_train +0.02 / +0.02 / +0.00%, DISTS +0.05 / +0.09 / +0.28%, oor −0.2 to −0.6%; dev −0.04%, +0.06%, −0.3%;
qrisp_train2 +0.01 / +0.05 / +0.08%, DISTS +0.02 / +0.08 / +0.21%, oor −0.1 to −0.4%; gameir_train −0.02 / −0.04 /
−0.16%, oor −0.1 / −0.2%; fh6_dev 0; srgd_test 0 / 0 / +0.08%; splat_dev −0.03 to −0.19%, DISTS −0.01 to +0.09%, oor
−0.1 to −0.8%. Stronger on photos and splats and lower overshoot everywhere, but QRISP DISTS rises with intensity and the
thinnest clean lines lose up to 0.17 codes at S 2.4.

**L1 decision.** The full ceiling (pm, `X_PMK 100`) is the P21 candidate: it is the only setting with no regression on
any measured axis (8 sets, thin lines, grain, impulses, HUD, temporal still / moving, HDR). pm50 is the documented
stronger alternative; its QRISP DISTS and thin-line cost do not justify it.

## P21 production candidate (2026-12-10)

`bench/experimental/AcuityP21c.fx` = P20 + L1 ceiling (HQ pixel / compute / temporal; `ACUITY_PEAK_CEILING`, default 1)
+ E1 tangent-detail skip (single-exit branch; the early-return form gave 64 FXC X4000 warnings). Fast and Lite unchanged.
- Parity (`_p21_parity.py`): vs the evidence variant (P21x `X_PEAKMODEL=1 X_TDSKIP=1`) HQ pixel spaces 1–4 max 4.4e-6
  (float order of P21x's allowance restructure), compute and temporal 0 at S 0.8 / 2.0; Fast / Lite vs P20 0;
  `ACUITY_PEAK_CEILING=0` vs P20 0 on every path.
- Mirror: `candidate_ref.PEAK_CEILING` (L1) and `GROWTH_RULE` (P20's rule, missing from the mirror's `sequence`: P20's
  own two-pass case failed at 0.0116). `candidate_gpu` on the `ACUITY_TANGENT=0` copy: 245 / 245 pass (spatial max SDR
  0.0035, scRGB 0.020 = the bilinear allowance; two-pass ≤ 4.9e-4) (`claude_p21_gpu_validation.json`).
- Compiles 4116 / 0 errors / 0 diagnostics (`claude_p21_compile.json`); D3DCompile 1372 / 0 warnings
  (`claude_p21_warning_check.json`).
- RGA gfx1100 (`claude_rti_p21.json` vs `claude_rti_p20.json`), COST = VALU + 3·TRANS: HQ A1 pixel 580 → 604 (perf) / 616
  → 651 (normal), compute 281 → 321 / 333 → 384, temporal 354 → 394 / 415 → 466, fixed HQ 339 → 381; VMEM equal (perf),
  +1–2 in normal mode (the skip branch); VGPRs −14 to +2; no scratch.
- Timing `_time_variants.py` (pixel path; `claude_timing_p21.json`, `_perf.json`): HQ default +3.4 / +2.7 / +2.8%
  normal (1080p / 1440p / 4K; 4K 0.678 → 0.697 ms), +2.0 / +1.9 / +1.6% Performance Mode; HQ fixed +5.4 to +6.0%; Fast
  and Lite within ±0.3%.
- Path timing `_p20_time.py` (interleaved, SDR; `claude_p21_time.json`, `_perf.json`), P20 → P21, default temporal path:
  normal 1080p sharp / soft 0.199 / 0.226 → 0.202 / 0.229 ms, 4K 0.834 / 0.930 → 0.834 / 0.936 ms; Performance Mode
  1080p sharp 0.177 → 0.180, 4K sharp / soft 0.760 / 0.786 → 0.767 / 0.799 ms.

**Decision: P21 = AcuityP21c promoted** (`Acuity.fx` = `bench/baselines/AcuityP21.fx`, SHA `0e635202…`). Basis: the
ceiling improves selectivity (impulse amplification down about a quarter, lines and grain unchanged), lowers detail error
on 8 / 8 sets and overshoot on 8 / 8 at matched intensity, and moves no perceptual, HUD, temporal or HDR measure the wrong
way beyond ±0.05%; cost +0.3 to +1.7% on the default path. The perceptual gain is small (≤ 0.2% LPIPS); the larger gains
measured this cycle (C4 line) all broke the overshoot / noise rule and stay unshipped (W30).

## C2 staircase (aliasing) cue, Tier 1 (2026-12-10): rejected at screening

Cue: tangent second difference |L(c + t) + L(c − t) − 2c| / (|Sobel gradient| / 8), t the Sobel tangent, bilinear in the
3×3 window. Synthetic edges at 3–80° (median / p90 over edge pixels): anti-aliased + σ 0.7 blur 0.06–0.28 / 0.11–0.39;
point-sampled (hard aliasing) 0–0.04 / 0.78–1.68; aliased + σ 0.5 0–0.31 / 0.26–1.02; aliased + σ 0.8 0.30–0.43 (p90) =
anti-aliased; noise median 2.4, smooth texture 0.78. The cue separates only unfiltered staircases (which P20 already reads
as sharp: low slope-overlap ratio); after the ~0.5–1 px filtering of TAA / TAAU output it overlaps blurred edges, and
texture overlaps both. A 3×3 window cannot see staircase periods longer than 3 px. No shader variant built.

## E2 compute workgroup edge (2026-12-10): 16 kept

`_p21_group.py` (harness CS wrapper's `numthreads` matched to the copy; the fixed 16×16 wrapper had made both copies
look wrong). Parity vs 16: `_ACUITY_GROUP 8` bit-exact on compute and temporal; 32 differs by up to 0.18 (not
investigated: it is slower). 4K sharp tile, interleaved, normal mode: compute 0.746 → 0.908 ms (8) / 0.748 → 0.856 ms
(32); temporal 0.833 → 1.224 ms (8) / 0.836 → 0.969 ms (32). 16×16 is fastest; runs stopped after the 4K rows.

## L3 ring-bounded margin (2026-12-10)

`X_RING` (P21x): the limiter margin past the 3×3 range is min(margin, k·(2 px axis-ring extreme − 3×3 extreme)), so a
pixel whose 2 px support does not extend beyond its 3×3 range gets no margin (no new extrema past the 5×5 cross). k =
100%. Variants vs production P21: p21r (P21 + L3), c4mr (c4m + L3). Thin probe (`claude_p21_thin_ring.json`; P21 / p21r
/ c4mr): p21r = P21 within 0.03 codes line RMSE, grain gain equal or up to 0.005 lower, impulses equal; c4mr keeps c4m's
grain increase (σ 0.7 grain 1.5 S 2.4 1.201 / 1.196 / 1.244). 8 sets running.
p21r vs P21 (`claude_p21_sets_p21r.json`, partial): bsds_val LPIPS +2.18 / +1.19%, DISTS +1.52 / +1.31%, detail RMSE
+0.19 / +0.27, oor −7.6 / −5.6%. Rejected, queue stopped (c4mr not run): removing the margin where the 2 px support ends
costs photographs more than any gain measured this cycle. With L2 (coherence margin cut) this is the second limiter that
lowers overshoot vs reference and raises LPIPS, DISTS and detail RMSE together: on BSDS the margin past the local range is
part of what the reference-based measures reward, so W30 is not a limiter defect that a tighter bound fixes.

## Variable frame time and frame generation (2026-12-10, validation of P21's temporal default)

`_p21_temporal.py` modes: `P21_MSJIT=8.33,25` (per-frame time uniform 8.3–25 ms, seeded by frame; VRR) and `P21_FG=1`
(frame generation after ReShade: an interpolated frame, the mean of its neighbours, between real frames, 8.35 ms each;
scored on real frames). QRISP still segments, temporal vs spatial (P20 pixel path) at g_mid 1.10 / 1.15 / 1.25:
- VRR (`claude_p21_temporal_still_vrr.json`): P21 amplification −8.3 / −11.7 / −14.7%, LPIPS +0.18 / +0.05 / −0.07%;
  intensity bias +5.1% (S 0.8) / +4.4% (S 1.5). Same as a constant 16.7 ms (−8.4 / −11.8 / −14.9%, +5.0%): with
  jitter the history follows the mean frame time; no instability.
- Frame generation (`claude_p21_temporal_still_fg.json`): amplification −10.3 / −14.5 / −18.0%, LPIPS −0.03 / −0.43 /
  −0.78%; bias +7.1% / +6.2% (between constant 60 and 120 fps, W29). The interpolated frames add averaging; no
  artefact from blending real and interpolated corrections.
- P21 vs P20 T within ±0.03% on every measure in both modes.

## K1 joint chroma limit (2026-12-10): rejected

`ext/p21work/AcuityP21_k1.fx` = P21 with the chroma step scaled by one factor (largest t ≤ 1 keeping every colour
difference in its 3×3 range) instead of per-channel clamping: the step keeps its direction, so it stays luma-free and
hue-preserving. `_p20_sdrchroma.py` (A = P21, B = K1; colour-difference RMSE vs reference, LPIPS, DISTS; S 0.8 / 1.6;
`claude_p21_k1_chroma.json`): gameir_test crmse −0.45 / −0.89%, LPIPS −0.03 / +0.01%; qrisp_train −0.05 / −0.17%, LPIPS
−0.02%, DISTS +0.05%; srgd_test −0.04 / −0.18%, but LPIPS +0.12 / +0.26%, DISTS +0.12%; bsds_val crmse +0.34 / +0.72%;
fh6_dev and dev unchanged (chroma term inactive: regions read sharp). Colour error moves ≤ 0.9% either way and the
perceptual cost on SRGD outweighs it; per-channel clamping is kept (A4's leakage stays negligible).

## E3 occupancy / per-pass cost (2026-12-10): no actionable target

RGA gfx1100 (`claude_rti_p21.json`, perf mode): VGPRs HQ main PS 108, temporal CS 55, compute CS 53, apply PS 60,
gradient pre-pass 59, Fast PS 54, Lite PS 45, regional cell PS 221 (cost 901, the only high-register shader); no
scratch anywhere. Per-pass D3D11 timing on the RTX 5070 (`_time_breakdown.py`, `claude_p21_breakdown.json`): the
statistics passes (block, cell, scale) cost +0.032 ms (Fast) / +0.033 ms (Lite) at 4K, so the cell pass's registers do
not matter; HQ's +0.315 ms "stats" share at 4K is the full-resolution gradient pre-pass (P17h: ~0.23 ms of it), whose
fusion with the compute pass was rejected in P20 (H8). The compute tile layout is row-major 32-bit (`AcuityTileLuma`,
`AcuityTileCue`, `AcuityTileHistory`; stride 1 word across a wave's x, conflict-free) plus one float2 array
(`AcuityTileSlope`, 2-word stride: 2-way bank aliasing at most); the 8×8 / 32×32 timings (E2) bound what tile changes
can gain. No efficiency candidate is left that is not already measured.

## E4 Lite and history access (2026-12-10): no new candidate

P21 per-pass timing (`claude_p21_breakdown.json`, 4K): Lite fixed 0.059 ms + statistics 0.033 + regional read and
band term 0.087 = 0.179 ms, the same split as W8 / W17 (`claude_timing_breakdown_o1.json`: 0.058 / 0.032 / 0.079).
The band term's 8 fetches are the kernel minimum (README H17 / W17); the 4-fetch kernel (H25) is already the opt-in
`ACUITY_LITE_FAST_BAND=1` (−15% time, +0.001 to +0.003 LPIPS on sharp content). Lite has no history. The temporal
history reads were moved to the shared tile in P20 (H9: VMEM 17 → 9, perf mode) and RGA shows VMEM 9 for P21's temporal
CS (the remaining reads: one history word per pixel, the apron, the regional lookup and the pre-pass). No new
justification for a Lite or history-access change; not repeated.

## K2 HDR chroma with the joint limit (2026-12-10): rejected (W28 stays)

`ext/p21work/AcuityP20x_hdrk1.fx` = P20x `X_HDRCHROMA=1` (P20 H7) with K1's joint limit; `_p20_hdr.py` vs P20 (no HDR
chroma), 6 sets, HDR10 / HLG / scRGB, S 0.8 / 1.6 (`claude_p21_hdrchroma_k1.json`; H7 without the joint limit in
brackets, `claude_p20_hdr_chroma.json`): colour-difference RMSE vs reference gameir_test +1.6 to +3.5% (+2.0 to +4.4%),
srgd_test 0 to +1.2% (+0.1 to +1.7%), arm_nss +0.1 to +0.5% (+0.1 to +0.7%), qrisp_train −0.3 to +0.3% (−0.3 to +0.6%);
LPIPS srgd_test −0.36 to −0.82% (−0.40 to −0.98%), others within ±0.1%; fh6_dev and dev unchanged (term inactive). The
joint limit removes about a fifth of H7's colour error, keeps most of its SRGD LPIPS gain, and still raises colour error
on 3 of 4 active sets. Not adopted.

## T9 frame-count history weight (2026-12-10, analysis from the FPS sweep; no run needed)

Alternative to W29's ms-based half-life: a per-frame weight fixed at its 60 fps value. On still segments the harness
feeds the same TAAU frames at every rate and only the weight changes, so this rule reproduces the 60 fps row of the
sweep exactly at any frame rate. At 240 fps it would give (vs P20 T at 240 fps, g_mid 1.10 / 1.15 / 1.25): bias +5.0%
instead of +9.9% (S 0.8); LPIPS vs spatial +0.18 / +0.06 / −0.10% instead of +0.64 / +0.29 / −0.37% (better at low
intensity, worse at high); still-camera shimmer reduction −8.4 / −11.8 / −14.9% instead of −12.4 / −17.0 / −20.1%. At
30 fps it raises the bias from +2.8 to +5.0% and the time constant doubles (more lag after cuts). It moves the
frame-rate dependence from intensity to stabilisation and lag rather than removing it, with no net quality gain; not
adopted. W29 stays a documented trade-off.

## T10 per-pixel history state for the confidence stretch (2026-12-10): rejected (trails)

Follows T6's conclusion that a per-pixel convergence signal is needed. The history word's correction half gives up its
2–3 low f16 mantissa bits (relative error ≤ 2^-8 of the stored correction; the counter alone, `st0`, matches P20 T in
the ghost harness to ±0.001 codes). `X_STILLCNT 1` (T10a): a 0–3 count of consecutive frames whose luma change is
below X_STILLT % of the match tolerance; the cs1000 stretch scales with count/3. `X_STILLCNT 2` (T10b): the last
direction of the centre-luma change plus a run of same-direction changes above 10 % of the tolerance; the stretch is
removed once the run reaches X_RUN (a pan moves the luma one way, shimmer flips). Ghost harness
(`claude_p21_ghost_t10.json`, `_t10b.json`), mean codes vs P20 T (S 0.8 / 2.0); stills (`claude_p21_temporal_still_t10.json`,
`_t10b.json`, summary `claude_p21_summary_still_t10.json`), vs P20 T at g_mid 1.10 / 1.15 / 1.25:

| variant | pan trails fh6 / dawnwalker | disocclusion | still LPIPS | still DISTS | bias S 0.8 |
|---|---|---|---|---|---|
| cs1000 (T4) | +98 / +73%; +201 / +131% | +40 / +41%; +71 / +79% | −0.13 / −0.41 / −0.67% | −0.15 / −0.30 / −0.36% | +7.50% |
| cs1000m2 (T6) | +23 / +16%; +22 / +15% | +30 / +30%; +36 / +37% | −0.10 / −0.17 / −0.23% | −0.02 / −0.07 / −0.11% | +6.02% |
| s25 (T10a) | +10 / +7%; +1 / +1% | +20 / +22%; +21 / +26% | −0.05 / −0.07 / −0.11% | +0.01 / +0.04 / +0.06% | +5.43% |
| s10 (T10a) | not run | not run | −0.00 / −0.01 / −0.00% | 0.00 / +0.02 / 0.00% | +4.85% |
| csr2 (T10b) | +42 / +39%; +50 / +44% | +35 / +37%; +64 / +74% | −0.09 / −0.37 / −0.62% | −0.09 / −0.25 / −0.33% | +6.92% |
| csr3 (T10b) | +50 / +45%; +69 / +58% | same as csr2 | −0.09 / −0.37 / −0.64% | −0.12 / −0.28 / −0.37% | +6.98% |

A change-magnitude count cannot separate the two cases: shimmering pixels are by definition the ones whose luma
changes every frame, so s25 keeps a fifth of the still gain and s10 none. Direction coherence keeps ~90% of the still
gain and halves cs1000's pan trails, but a 0.1–0.3 px/frame pan leaves many pixels without a monotone centre change
(flat or symmetric neighbourhoods), and those trail. No variant keeps trails at or below P20 T, which the goal and
CLAUDE.md require; csr2 is the best frontier point so far (still LPIPS −0.62% at g 1.25 for +40–50% pan trails). Kept
as `X_STILLCNT` / `X_RUN` in P21x. The T line stays closed until a cheaper motion signal exists (motion vectors are out
of scope).

## S2 / N2 intentional blur and ramp noise (2026-12-10): weakness found (W32), candidates rejected

**Probe** (`_p21_dof.py`, `_p21_flatnoise.py`; Kodak 24, reference = image with one half defocused (Gaussian σ 3, soft
vertical mask), input = reference ⊗ Gaussian 0.8 + Gaussian noise 1/255): mirror, adaptive vs fixed
(`claude_p21_dof.json`): error in the defocused half rises from 0.82 codes (untouched) to 1.16 / 1.62 / 2.07 at S 0.8 /
1.6 / 2.4 (fixed 1.25 / 1.78 / 2.25) while the in-focus half falls 7.76 → 6.39 / 5.67 / 5.55. Without noise
(`claude_p21_dof_n0.json`) the defocused half improves at S 0.8 (0.33 → 0.10), so the cost is noise. Luma noise gain,
real P21 shader, pixel path (`claude_p21_flatnoise_gpu_p21.json`): defocused 1.53 / 2.07 / 2.50, in focus 1.59 / 2.20 /
2.71 (mirror fixed 1.67 / 2.41 / 3.07). **Mechanism:** the grain support compares the central-difference gradient with
the regional noise floor; on smooth ramps (defocus, sky and shading gradients) the gradient is large (2.26 codes RMS vs a
0.72-code floor in the probe, support 0.70), so the noise riding on the ramp is sharpened. Pooling the same gradient
energy (N1, mirror toggle `SUPPORT_POOL`) changes nothing (1.545 → 1.52–1.54).

**N2 curvature support** (`X_LAPSUP`, P21x): Wiener-style support from the 4-neighbour Laplacian energy at the centre
and the 1 px cross (existing taps), minus X_LAPSUP % of the white-noise Laplacian energy (1.25 T²). Defocused-half noise
gain (GPU, `claude_p21_flatnoise_gpu_n2.json`): 1.17 / 1.45 / 1.74; in focus 1.48 / 2.04 / 2.53. Variants vs P21 on 8
sets (`_p20_sets.py`, 16 tiles, pixel path, matched g_mid; `claude_p21_sets_n2.json`, `_n2m.json`, `_n2r.json`; LPIPS /
DISTS / overshoot at g 1.25):

| variant | bsds_val (native) | splat_dev | srgd_test | dev | fh6_dev | qrisp_train | gameir_train | qrisp_train2 |
|---|---|---|---|---|---|---|---|---|
| n2 (α 200) | −11.2 / −6.0 / +1.3% | −4.7 / −6.1 / +5.5% | −0.70 / −4.2 / −0.7% | −0.23 / −3.1 / −0.4% | −0.06 / −0.08 / 0% | +0.09 / 0 / −0.1% | +1.00 / +0.80 / −0.4% | +1.68 / +1.29 / −0.4% |
| n2m (min with P21 support) | −11.1 / −5.4 / −2.4% | −2.8 / −4.1 / +2.9% | −0.65 / −4.1 / −0.7% | | | | +0.84 / +0.74 / −0.6% | +1.69 / +1.34 / −0.5% |
| n2m50 (α 50) | −7.1 / −4.0 / −1.2% | −2.9 / −3.1 / +1.7% | −0.52 / −2.9 / −0.5% | | | | +0.61 / +0.45 / −0.4% | +1.04 / +0.72 / −0.4% |
| n2r (ramps only, ratio 4–8) | −8.5 / −5.1 / +0.2% | −3.9 / −4.9 / +2.5% | −0.74 / −4.2 / −0.7% | | | | +0.64 / +0.43 / −0.1% | +1.19 / +0.83 / −0.4% |
| n2r8 (ratio 8–16) | −5.9 / −3.5 / +0.2% | −2.7 / −3.2 / +1.1% | −0.79 / −4.0 / −0.6% | | | | +0.33 / +0.16 / 0% | +0.75 / +0.48 / −0.2% |

(n2 at equal Strength gives the same picture; mid-band gain moves ≤ 1.2%.) Large gains where content carries grain or
noise (native photographs, splat renders, SRGD) and a consistent loss on clean game TAAU / upscaled frames (QRISP2
+0.75 to +1.7%, GameIR +0.3 to +1.0% LPIPS at g 1.25), plus splat overshoot +1 to +5%. The loss shrinks with the
suppression but never reaches zero, and SRGD's gain does not (its gain comes from ramps, QRISP2's loss too):
low-amplitude texture on shaded surfaces looks like ramp noise to a single-frame local test, the inseparability recorded
in README's H1/H4 round. **Not adopted** (Acuity's domain is real-time game output, where it regresses). Kept as
`X_LAPSUP` / `X_LAPMIN` / `X_LAPRAMP` in P21x; a temporal noise estimate (texture is stable, noise is not) is the
evidence that could separate them (W32).

## G3 corners and junctions (2026-12-10): no defect

`_p21_corner.py` (`claude_p21_corner.json`): 4 synthetic 512² scenes rendered at 8× and box-downsampled (rotated squares,
30° and 45° wedges, T and X junctions of 6 px bars, random angles and contrasts), input = reference ⊗ Gaussian 0.8,
pixel path. Luma RMSE vs reference (codes) within 3 px of a vertex / on straight edges ≥ 6 px from any vertex: input
11.00 / 13.47; P21 S 0.8 / 1.6 / 2.4: corners 7.44 / 4.86 / 3.91, edges 7.72 / 3.42 / 2.43. P21 with TANGENT 0 is
identical to ±0.006 codes: on this content the edge-directed terms are faded out (regional softness gate), so they do not
round corners or blur junctions. Corners recover less than edges (ratio 1.4–1.6 at S ≥ 1.6): a corner tip needs headroom
past its 3×3 range, which the range limiter gives only through the peak allowance; opening it more is the overshoot trade
(W30). Plain USM σ 1 (k 0.6–3.0) never gets below 6.87 corner / 8.13 edge codes on the same scenes. Nothing to fix.

## H11 HDR levels probe (2026-12-10): correct; H12 / H12k scRGB working curve rejected

`_p21_hdrlevels.py` (`claude_p21_hdrlevels.json`): gray 32 px stripes between L and 4L, L = 0.05 / 0.5 / 5 / 50 / 500 /
2000 nits, blurred (Gaussian 0.8) in linear light, encoded as SDR (≤ 100 nits), scRGB, HDR10 and HLG (≤ 1000 nits); P21,
pixel path, S 1.6; error in PQ codes (1023 scale) of the decoded output. No non-finite or negative output in any space;
overshoot and undershoot past the step ≤ 0.6 / 1.1% of the step at every level (largest in deep shadow, HLG). PQ RMSE
input → P21: HDR10 2.54 → 1.22, 5.02 → 2.73, 7.94 → 4.81, 10.33 → 6.79, 11.43 → 7.88, 11.40 → 6.64; scRGB 1.09, 2.36,
4.41, 7.30, 9.81, 9.66; HLG 1.05, 2.16, 3.51, 6.32; SDR 1.10, 2.25, 2.53. scRGB highlights (≥ 500 nits) recover least:
its working curve √Y/(1+√Y) has its knee at 80 nits, so an edge blurred in linear light is strongly skewed above it and
the range limiter holds the correction (mirror: |delta| 0.014 vs 0.023 for HDR10 on the same edge; the luminance-gain cap
is not involved).

**H12** (`_p21_h12.py`, mirror): scRGB on PQ like HDR10. Highlights 8.83 → 6.67 (500 nits), 9.67 → 6.91 (2000), but
shadows and mid-tones worse (0.77 → 0.91, 1.72 → 2.11, 3.43 → 3.83), where the real HDR sets live (paper white 203
nits). Not built. **H12k** (`X_SCK`, `_p21_h12k.py`): √Y/(k+√Y), knee at 80 k² nits, square-root shape kept below it.
Mirror k 2 / 4 improve every level (k 4: 0.76, 1.56, 2.74, 4.33, 6.48, 7.74) with deep-shadow overshoot 0.5 → 1.6% of the
step; GPU k 4 (`claude_p21_hdrlevels_sck4.json`): 1.05, 2.20, 3.76, 5.63, 7.69, 7.55, undershoot 0.7 → 1.8%. Real sets in
scRGB (`_p20_hdr.py` with `P20_HDR_SPACES=2`, `claude_p21_hdr_sck4.json`, k 4 vs k 1 at equal Strength 0.8 / 1.6):
gameir_test LPIPS +0.92 / +1.40%, arm_nss LPIPS −1.81 / −1.75% but DISTS +2.05 / +2.68%, srgd −0.13 / −0.24%, fh6 −0.18
/ −0.11%, qrisp −0.05 / −0.43%, dev +0.06 / +0.23%; colour error −0.1 to −2.2%. The larger k acts mostly as more
intensity in the 0–203 nit range (game set worse, metric split on arm_nss). Rejected; the highlight shortfall is recorded
under W28's HDR entry as a known scRGB limitation (emissives above ~500 nits restore about half as much as in HDR10).

## R1 multiscale cells: regional statistics on 32 px cells (2026-12-10): rejected (intentional blur)

**Invalid, superseded by R1b below:** `_p21_cells.py` imported `_p9_pareto`, which sets `candidate_ref.BAND = None`, so
these mirror runs had no band term.

`_p21_cells.py` (mirror, HQ, TANGENT-0 model; 8 tiles per set; B = C px cells vs A = shipping 64 px, matched g_mid; C 64
reproduces the shipped `regional()` exactly). LPIPS / DISTS / overshoot:
- both maps on 32 px (`claude_p21_cells32.json`): dev −4.40 / −5.36 / −7.2% (g 1.15), fh6_dev −2.30 / −4.08 / −2.6%,
  gameir −0.16 to −0.35% LPIPS but DISTS up to +0.67% and detail RMSE worse, qrisp_train2 ≈ 0 / up to +0.76%, srgd up
  to +0.87 / +0.58%, splat_dev +2.2 to +3.6 / +2.7 to +3.8%; overshoot lower on all.
- ablation (`_m.json`, `_q.json`, `P21_CELL_PART`): the noise floor on 32 px cells (a minimum over 16 blocks) causes the
  splat and SRGD losses; the softness map on 32 px (noise floor kept at 64 px, R1m) gives dev −3.75 / −6.21 / +0.6%,
  fh6 −2.10 / −3.51 / −1.6%, splat, srgd, gameir, qrisp_train, qrisp_train2 within ±0.2%, but **bsds_val (native
  photographs) +5.73 / +4.34%**, detail RMSE +1.06.

The finer softness map localises soft regions; on game upscaler output (dev, fh6) those are recoverable blur, in native
photographs they are depth of field, which then gets the soft-region treatment (peak allowance, pixel term). The
192 px footprint of the shipped 64 px cells and 3×3 median is what keeps intentional blur from being singled out. Same
inseparability as S2 / W32 (a single-frame cue does not tell recoverable from intentional blur); not built in the shader.

## M2 adaptive mode 2 consistency (2026-12-10): documented, no change

P21 with `ACUITY_ADAPTIVE=2` (`ext/p21work/AcuityP21_a2.fx`, forced past the harness define) vs default mode 1, 8 sets
(`claude_p21_sets_a2.json`, 16 tiles, pixel path). **Intensity consistency:** mid-band gain g_mid at equal Strength 1.6
spans 1.233–1.288 across the 8 sets in mode 1 and 1.182–1.372 in mode 2 (0.5–2× regional strength), 3.5× the spread;
mode 2 raises intensity on SRGD, GameIR, splat (+0.05 to +0.13) and lowers it on BSDS, dev, fh6. **Equal Strength**
(LPIPS B vs A, S 0.8 / 1.6 / 2.6): bsds −12.5 / −15.0 / −15.1%, dev −2.3 / −6.5 / −7.4%, fh6 −0.4 / −3.6 / −4.9%,
qrisp −5.1 / −2.6 / +0.2%, qrisp2 −2.6 / −2.5 / −1.4%, gameir −3.5 / 0.0 / +3.3%, srgd −3.9 / +15.6 / +23.9%, splat
+9.1 / +13.3 / +11.2%. **Matched g_mid:** worse on 6 of 8 (bsds +14.8%, srgd +3.2 to +3.3%, splat +0.5 to +2.5%, qrisp
+1.2 to +1.8%, gameir +0.2 to +0.9%, qrisp2 −0.2 to +0.6%), better on dev −2.3% and fh6 −0.5%. Mode 2's reference
fidelity at equal Strength comes from setting the intensity per region (less on sharp-reading content), not from better
selection, and its intensity is much less consistent across content. README's mode-2 wording now says so. Default stays 1.

**R1b (corrected, band term restored; `claude_p21_cells32b_m.json`)**, softness map on 32 px, noise floor on 64 px, vs
64 px (mirror, 8 tiles, LPIPS / DISTS / overshoot at g 1.25): dev +5.24 / +9.69 / +10.1%, fh6 +0.94 / +1.47 / +1.3%,
qrisp_train +1.03 / −0.54 / −2.0%, qrisp_train2 +0.90 / +0.34 / −0.9%, gameir +0.03 / −0.10 / −0.4%, srgd −0.03 / −0.21
/ 0%, splat −1.33 / −0.71 / −0.9%, bsds_val −4.48 / −3.17 / −7.5%. With the band term the picture reverses: finer cells
lose on the game sets (dev, fh6, QRISP) and gain on photographs and splat. Rejected either way (game-set regressions).
The intentional-blur interpretation above came from the invalid runs and is withdrawn.

## M1 per-pixel band blend (multiband residual adaptation, 2026-12-10): rejected

The pixel-scale detail term and the 5×5 band term are blended by the regional softness gate w only. Mirror toggle
`LOCAL_GATE` (`_p21_mirrorab.py`, band term restored; 8 tiles, LPIPS / DISTS / overshoot at g 1.25):
- **max(w, confidence²)** (`claude_p21_m1bmax2.json`; pixel term on confidently blurred structure in sharp regions):
  dev +10.5 / +24.8 / +14.6%, fh6 +9.6 / +18.3 / +7.9%, bsds +14.3 / +11.1 / +12.7%, others within ±0.3%. Rejected.
- **w × confidence** (`claude_p21_m1bmul1.json`; band term on low-confidence pixels in soft regions): bsds −23.2 /
  −16.1 / −10.1%, splat −15.0 / −12.8 / −6.6%, dev −4.65 / −11.3 / −4.1%, srgd −1.35 / −4.5 / −0.8% (−3.5% at g 1.35),
  fh6 −0.38 / −1.10 / −0.1%, but **gameir +5.09 / +1.35 / +1.8% and qrisp_train2 +8.39 / +4.48 / −2.9%**. The band
  term's stronger noise support (3× floor) suppresses grain and noise on low-confidence pixels (photographs, splat), and
  discards the pixel-scale texture the TAAU / Lanczos game frames carry there: the same texture-vs-noise split as N2
  (W32), far larger. Rejected (game-set regressions of 5–8%); recorded as the largest single-frame lever for noisy
  content found in P21.

(The first M1 / R1 runs, `claude_p21_m1max2.json`, `_m1mul1.json` (stopped), `claude_p21_cells32*.json` without `b`,
had `BAND = None` through `_p9_pareto`'s import and are not evidence.)

## T11 noise-aware temporal grain rejection (2026-12-10): rejected (trails, still LPIPS)

Probe `_p21_tgrain.py` (Kodak ×8, half defocused, blur 0.8, 24 static frames, Gaussian noise 1 code either new per
frame or fixed; real shader, S 1.6, 60 fps; luma noise gain over frames 16–23, defocused / in-focus halves;
`claude_p21_tgrain_*.json`). P21: pixel path 2.21 / 2.25 for both noise kinds; temporal path dynamic 1.95 / 1.91,
static 2.21 / 2.25 (fixed noise is indistinguishable from texture, as expected). Three limiters in P21x, each scaled
by the regional noise floor √gate.y:
- `X_NOISETOL` (history-match tolerance += k% noise): 100 / 200 / 400 → dynamic 1.90 / 1.88 / 1.87 (defocused).
- `+ X_NOISERAD` (pull radius += k% noise, tolerance 200): 100 / 300 → 1.79 / 1.76.
- `+ X_GMODE 4` (growth within τ% noise blended instead of taken; T1's gate scaled by noise, not radius; radius 300,
  tolerance 200): τ 100 / 300 → **1.71 / 1.76** and **1.57 / 1.66**. Static rows unchanged in every variant.

Real content (`claude_p21_temporal_still_t11.json`, `claude_p21_ghost_t11.json`, vs P21 T): QRISP still segments,
equal Strength, LPIPS ng100 / ng300 +0.55 / +1.23% (ScifiBase), +0.42 / +1.39% (SunTemple 32), +0.42 / +0.54%
(SunTemple 12), amplification −1 to −2.5%; ghost trails (mean codes, S 0.8 / 2.0) fh6 pan 0.129 / 0.143 →
0.184 / 0.253, dawnwalker pan 0.145 / 0.185 → 0.281 / 0.479 (max 22 codes), disocclusion +30 to +50%. The game
renders' regional noise floor is high enough that the wider tolerance and radius accept stale history under motion,
and the growth gate holds back converging TAAU detail. Rejected. Without motion vectors the history cannot tell
frame-to-frame grain from small real change at this level; W32 stays open.

## M1q noise-gated band routing (2026-12-10): screening and Tier 2

M1 (`w × confidence`) gained on noisy content and lost on clean game texture; the regional noise floor separates the
two (median per set, codes: bsds 1.21, splat 0.92, fh6 0.37, qrisp2 0.31, gameir 0.13, dev / srgd / qrisp 0). **M1q**
(`LOCAL_GATE=("mulq", 1, lo, hi)`; P21x `X_M1Q`, HQ and Fast): band weight w × (1 − r (1 − confidence)), r = ramp of the
regional noise floor from lo to hi codes; the band is fetched wherever w < 1 or the floor exceeds lo.
- Mirror screen (8 tiles, matched g_mid, LPIPS): ramp 0.8–1.6: bsds −18.4, splat −7.9, gameir +0.06 to +0.23%;
  1.0–2.0: bsds −14.5, splat −4.7 to −5.6, gameir +0.03 to +0.09%; 1.2–2.4: bsds −11.2, splat −3.3 to −4.0, gameir
  +0.02 to +0.03%. **Selected 1.0–2.0** (`claude_p21_m1q*.json`).
- GPU parity vs mirror (TANGENT 0, bsds / splat, S 0.8–2.4): max 2 codes, mean RMS 0.019 (P21 variant 0.016).
- GPU 8 sets vs P21 (`claude_p21_sets_m1q.json`, HQ, matched g_mid): bsds −6.14 / −4.80% (LPIPS / DISTS), oor −5.8%;
  splat −2.0 to −2.7 / −1.5 to −1.8%, oor −1.9 to −2.5%; dev −0.83 / −1.46%; gameir +0.04 to +0.12 / ±0.04%, detail
  RMSE lower; qrisp, qrisp2, fh6, srgd 0. Fast (`_fast.json`): bsds −11.2%, splat −6.7 to −7.9%, dev −1.5%, gameir
  +0.14 to +0.35%.
- **Intensity-measure check** (`claude_p21_sets_m1q_g*.json`, `_p21_rescore.py`): the band term concentrates its gain
  in the g_mid band, so matching on g_mid favours it. HQ LPIPS at 25 / 50 / 75% of the overlap, matched on g_full
  (0.03–0.75 c/px): bsds −5.4 / −4.4 / −4.4%, splat −2.0 / −2.0 / −2.4%, dev −0.6 / −0.8 / −1.1%, gameir +0.12 / +0.12 /
  +0.07%; on gradient energy: bsds −1.7 / −1.4 / −1.3%, splat −1.5 / −1.7 / −1.9%, dev −0.35 / −0.47 / −0.62%, gameir
  +0.09 to +0.10%; on g_hi (0.30–0.75, favours the pixel term): bsds **+1.22 / +0.75 / +0.84%**, splat +0.05 / −0.26 /
  −0.32%, dev −0.1 to −0.2%, gameir +0.06 to +0.11%; at equal Strength (S 0.8–3.2): bsds +0.15 to −0.36%, splat −0.38
  to −0.89%, dev −0.12 to −0.73%, gameir +0.06 to +0.10%. Fast: equal-Strength bsds +1.49% at S 0.8. The gain on splat
  and dev holds under every measure; on photographs it depends on the measure.
- Unchanged vs P21: ghost trails and disocclusion (fh6, dawnwalker; identical), temporal grain probe, the W32 flat-noise
  probe at 1–2 codes (the floor stays below 1 code there), HDR10 / HLG / scRGB sets (dev −0.03 to −0.1%, rest 0).
  Compile matrix 216 configurations OK; warnings as the P21-equivalent research variant (64, research-only path).

**Pre-registered held-out run (written before it runs, run once):** candidate frozen as P21x `X_PEAKMODEL=1 X_TDSKIP=1
X_M1Q=1 X_M1QLO=1.0 X_M1QHI=2.0` (`ext/p21work/AcuityP21v_m1q.fx`), HQ pixel path, 16 tiles, vs P21, on splat_test,
cap_test, dlss_test, gameir_test, qrisp_test, srgd_holdout. Accept for Tier 3 if: (1) at matched g_full and matched
gradient energy, no set is worse than +0.3% LPIPS or DISTS; (2) at least one noisy set improves by 1% or more on both
measures; (3) overshoot does not rise by more than 1% on any set. Otherwise M1q is documented and not shipped.

**Held-out result (`claude_p21_sets_m1q_heldout.json`, run once): not accepted.** LPIPS / DISTS at 25 / 50 / 75% of the
overlap, matched g_full: qrisp_test **+0.76 / +0.74 / +0.76%** LPIPS, DISTS +0.07 to +0.23% (gradient energy +0.61 to
+0.67%; equal Strength +0.41 to +0.74%; overshoot −0.4 to −0.7%, detail RMSE lower); splat_test −0.01 to −0.02%;
dlss_test +0.01%; gameir_test, srgd_holdout 0; cap_test had no tiles (n 0). Criterion 1 fails (qrisp_test above +0.3%),
criterion 2 fails (no held-out set improves by 1%: splat_test's noise floor mostly stays below the ramp). M1q is not
shipped. Reading: the regional noise floor does not reliably separate noise from fine texture on TAAU output (QRISP
test scenes reach the 1–2 code range with real texture); the gains came from the dev sets it was selected on.

## MV1 motion-compensated history, ceiling test with engine motion vectors (2026-12-10): not worth building

`_p21_mvoracle.py` (mirror temporal model, `candidate_ref.sequence` arithmetic; QRISP TAAU sequences, 6 moving segments
(every 10th) and the 3 still segments; history either in place (shader) or warped with the engine motion vectors,
bicubic, no history outside the frame; T11 rules = P21x nt200 / nr300 / ng300 scaled by the regional noise floor;
`claude_p21_mvoracle_{moving,still}.json`). Mean over segments vs P20 rule in place, equal Strength S 0.8 / 1.6 / 2.4,
temporal amplification / last-frame LPIPS / DISTS:
- moving, P20 rule + MV: −6.2 / −8.4 / −8.2% amp, LPIPS **+0.30 / +0.45 / +0.45%**, DISTS −0.14 / −0.34 / −0.59%
  (g_mid +0.008). In motion P20's history is already mostly rejected (spatial output: amp only +1.5% vs P20).
- moving, T11 + MV: amp −8.7 / −12.3 / −12.8%, LPIPS **+1.6 / +1.9 / +2.0%**, DISTS +0.48 / +0.06 / −0.48%.
- moving, T11 in place: amp −0.4 to −0.6%, LPIPS +0.4 to +0.5%.
- still (MV ≈ 0): P20 + MV = P20 within 0.2%; T11 ± MV amp −2.2 to −4.3%, LPIPS +0.8 to +1.2%.
Even exact motion vectors only buy a flicker reduction in motion (−6 to −13%) at a single-frame cost (LPIPS +0.3 to
+2.0%, DISTS split): resampled, blended history is less like the native reference than the current frame's correction.
An in-shader estimator would be cheaper-looking but strictly worse than this oracle, and costs extra passes. Motion
compensation is not pursued; T11 is not rescued by it (its LPIPS cost is in still views too).

## X1 residual-structure grain cue (2026-12-10): rejected at screening (same frontier as N2)

New cue (not tried before): in white grain the 3×3 Laplacian residual is anti-correlated between neighbours (lag-1
correlation −0.4 on the axes, +0.1 on the diagonals); along lines, edges and texture it approaches +1 in some
direction. Mirror toggle `SUPPORT_CORR = (lo, hi, k, r)`: grain support × [1 − (1 − f)(1 − s)], f = ramp of the
maximum directional lag-1 correlation of the residual pooled over (2r+1)² from lo to hi, s = residual energy /
(energy + k·1.25 T²) (strong residuals keep full support). Results (mirror, `claude_p21_x1*.json`):
- W32 ramp-noise probe (`_p21_flatnoise.py`, 1 code, defocused / in-focus noise gain at S 1.6; P21 mirror 2.19 / 2.30):
  (0.1, 0.5, 4, 1) 1.96 / 2.25; (0.1, 0.5, 16, 2) **1.82 / 2.23**; (0.0, 0.4, 16, 2) 1.96 / 2.26; (−0.1, 0.3, 16, 2)
  2.07 / 2.28. N2 reached 1.45 on the GPU.
- 8 sets, (0.1, 0.5, 16, 2), LPIPS / DISTS at g_mid 1.25: qrisp_train2 **+0.51 / +0.53%**, gameir **+0.16 / +0.42%**,
  qrisp +0.03%, fh6 −0.13 / −0.21%, dev −0.21 / −0.77% (oor −2.1%), srgd −0.08 / −0.24%, splat −0.02 / −0.30%, bsds −4.19
  / −1.30% (oor −4.4%).
- (−0.1, 0.3, 16, 2): qrisp_train2 +0.06 / +0.10%, gameir +0.02 / +0.06%, bsds −0.74 / −0.37%, dev −0.03 / −0.21%; grain
  gain 2.07 (−5%).
Protection and game-texture cost scale together, as with N2 / M1 / M1q, at about a third of N2's cost per unit of
protection but also less protection: part of the TAAU texture (foliage, gravel, stochastic detail) has grain-like
residual statistics. Not taken to Tier 2. W32 stays open.

## H13 scRGB working curve with an untouched low end (2026-12-10): rejected

P21x `X_SCPW=1`: r/(1+r) up to r = 1 (80 nits, shipped curve bit-exact below), 1 − 0.5/√r above (C1 join; apply
inverts piecewise, target capped at r = 256). H11 levels probe (`claude_p21_hdrlevels_scpw.json`, real shader, S 1.6,
PQ-code RMSE after Acuity, P21 → H13, HDR10 in brackets): 0.05 / 0.5 / 5 nits identical (1.09 / 2.36 / 4.41); 50 nits
7.30 → **8.27** (6.79); 500 nits 9.81 → 9.62 (7.88); 2000 nits 9.66 → 8.54 (6.64); no non-finite or negative output.
The working range is bounded (< 1), so any C1 tail that gives the top highlights more slope must take it from roughly
80–500 nits (here the slope at 200 nits falls from 0.082 to 0.063); with H12 (PQ) and H12k (knee) this completes the
curve family: every working-curve change trades one luminance range for another. W28 stays open; a fix would have to
act on how corrections are measured or limited in compressed highlights, not on the curve.

**W28 mechanism (mirror diagnostic, H11 stripes blurred σ 0.8 in linear light, S 1.6).** Projection of the computed
correction on the ideal one (reference − input in working luma): scRGB 0.61 / 0.43 / 0.23 / 0.15 at 5 / 50 / 500 / 2000
nits, HDR10 0.55 / 0.49 / 0.45 / 0.43. The clip bounds are never reached (0% of edge pixels at the bound). The deficit
is one-sided: at 500 nits the ideal correction RMS is 0.015 on the bright side of the edges and 0.038 on the dark side;
Acuity delivers 0.014 and 0.008 (scRGB), against 0.021 / 0.017 of 0.023 / 0.043 in HDR10. Blur in linear light spills
highlight energy into the dark side; under the strongly compressive scRGB tail (1 − 1/(1 + √Y)) the dark side of a
blurred highlight edge is lifted far more than the bright side is lowered, and a near-symmetric high-pass correction
cannot produce that asymmetry. PQ is closer to logarithmic there, so the skew is smaller. This is the working-domain
trade-off already measured in P17 (T1: a more linear domain is worse overall), concentrated where the scRGB curve is
most compressive. Curve changes move the skew between luminance ranges (H12, H12k, H13). W28 is a documented domain
limit; a fix would need an edge-asymmetric correction (for example a linear-light estimate of the dark-side spill),
which is not attempted in P21.

## H14 / H15: scRGB highlight tail (P22)

Mechanism (W28 diagnostic above): √Y/(1+√Y) flattens toward 1, so linear-light blur at highlight edges is skewed in working luma and the dark side gets almost no correction. Candidates keep the curve up to 80 nits and change only the tail.

- **H14** (0.5 + 1.265 (PQ(nits) − PQ(80)), C1): GPU levels probe (`claude_p21_hdrlevels_scpq.json`) PQ RMSE 50 / 500 / 2000 nits 7.30 / 9.81 / 9.66 → 6.89 / 7.88 / 6.64; real scRGB sets (`claude_p21_hdr_scpq.json`) LPIPS within ±0.16% (gameir +0.12 / +0.16%, arm DISTS +0.15 / +0.35%). Cost +56 to +100% in scRGB (two PQ pows per luma, `claude_p21_time_scpq.json`). Rejected for cost.
- **H15** (0.5 + ln(Y)/8, C1; one log2 per luma, one exp2 in apply): mirror PQ RMSE 50 / 500 / 2000 nits 6.05 / 6.82 / 6.85 (P21 6.23 / 8.95 / 9.80); GPU levels (`claude_p21_hdrlevels_sclog.json`) 7.17 / 7.94 / 6.47, ≤ 5 nits identical, no non-finite / negative output. Real scRGB sets (`claude_p21_hdr_sclog.json`, equal Strength 0.8 / 1.6): LPIPS qrisp 0.00, gameir +0.04 / +0.05%, arm −0.05%, srgd +0.01%, fh6 0.00, dev −0.02%; DISTS ≤ +0.12% (arm); colour error 0 to −0.03%; deviation from the SDR result lower on every set. Cost (`claude_p21_time_sclog.json`, tile ×4, worst case) +7 to +14%. **Promoted as P22** (`ACUITY_SCRGB_TAIL`).
- Limits: highlight evidence is synthetic (no real HDR content with a reference above 80 nits); the real sets sit mostly below 80 nits, where the curve is unchanged, so they test only for regressions. The GPU harness cannot run scRGB on the compute / temporal paths (P21 fails the same way); those paths call the same `AcuityLuma` / `AcuityApply`.
