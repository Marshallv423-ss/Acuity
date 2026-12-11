# P20 research record (started 2026-12-08)

Goal (owner, 2026-12-08): a demonstrably better successor to P19: restoration accuracy, perceptual clarity, texture
preservation, artefact resistance and temporal stability before performance. Baseline: P19 `d63eb0ce…`
(`bench/baselines/AcuityP19.fx`). Research shader: `bench/experimental/AcuityP20x.fx` (P19 + `X_*` switches; all defaults
reproduce P19); variants are written by `_p20_variant.py` into `bench/ext/p20work/`.

Each hypothesis below was written before its result. Decisions are holistic (no single threshold), but a change must not
trade one meaningful deficiency for another.

## H1 Still-camera shimmer and the temporal mode's per-frame cost

**Question.** P17 TH and P19 found that the history cuts still-camera flicker amplification (−11 to −13% at matched
g_mid) but makes the single frame about 1% worse by LPIPS. Is that a shader defect, a property of the test, or a real
trade-off?

**Diagnosis** (`_p20_diag_still.py`, `claude_p20_diag_still.json`, S 0.8 / 1.5, frames 22–29):
- SunTemple/0032 (reference nearly static, 0.11 codes frame to frame; input 0.35 codes): temporal is worse per frame
  on both LPIPS (+4.6%) and DISTS (+3.7%), and also when the 8-frame mean output is compared with the mean reference
  (+3.4% LPIPS).
- Temporal correction = 0.854 × spatial (regression, frame 29). Removing the final bound clamp (`X_HCLAMP=0`) changes
  this to 0.858: **the clamp is not the cause** (rejected).
- Per-frame correction magnitude (`p20_ts3`): temporal equals spatial exactly until the camera stops (SunTemple frame
  15, ScifiBase frame 22: the match rejects history while the view moves), then trails it by 0.016–0.02 codes while the
  spatial correction grows 0.130 → 0.146. TAAU keeps converging for ~15 frames after a stop, so the correction grows
  and the exponential history lags. **The still segments measure the post-stop convergence transient.**
- On frame 29, LPIPS treats the temporal output like a weaker correction (T 0.0771 ≈ spatial × 0.87 0.0777); MSE vs
  the reference prefers the temporal output (5.377 vs 5.401) and prefers the mean spatial correction most (5.324).

**H1a (pre-registered before the run):** following a growing same-sign correction faster (`X_GROW` = 50 or 0 %, the
history weight multiplier when |history| < |current| with the same sign) removes the lag without losing most of the
flicker reduction. Read-out (`_p20_temporal.py`, still and moving, vs P19 / P19 T at matched g_mid 1.10 / 1.15 / 1.25):
amplification, colour amplification, LPIPS, DISTS. Adopt if LPIPS / DISTS move toward P19 spatial while amplification
stays clearly below it, and moving segments do not regress.

## H7 Chroma restoration in HDR10, HLG and scRGB

**Question.** The chroma term (P17) runs only in SDR. Does extending it give HDR users the SDR benefit, without hue,
luminance or gamut problems?

**Variant** (`X_HDRCHROMA=1`): HDR10 / HLG: the SDR term unchanged, on code values with Rec.2020 luma (the shader's
luma for those spaces). scRGB: the term works on channels encoded like the scRGB luma, e(x) = sign(x)·√|x| / (1 + √|x|),
Rec.709 weights, 16 single off-axis fetches instead of 4 bilinear ones (bilinear means of linear light are not encoded
means), and decodes the result. The 3×3 range clamp of the colour differences keeps every output inside its
neighbourhood's colour range (gamut protection).

**Test (pre-registered):** `_p20_hdr.py`: 24 tiles each of qrisp_train, gameir_test, arm_nss, srgd_test, fh6_dev, dev,
converted to each HDR encoding (paper white 203 nits, 10-bit for PQ / HLG), pixel path, Strength 0.8 and 1.6, converted
back. Adopt if LPIPS / DISTS / colour-difference RMSE vs the reference improve in all three spaces (as the term does
in SDR), the HDR result moves closer to the SDR result, and no output is non-finite.

**H1a still-segment result** (`claude_p20_temporal_still_grow.json`, summary `claude_p20_temporal_summary_grow.json`;
3 segments, vs P19 spatial at matched g_mid 1.10 / 1.15 / 1.25):

| series | amplification | LPIPS | DISTS |
|---|---|---|---|
| P19 T (shipping history) | −11.4 / −15.7 / −19.3% | +1.06 / +1.17 / +1.01% | −0.09 / −0.67 / −1.28% |
| grow50 | −9.8 / −13.7 / −17.2% | +0.48 / +0.43 / +0.26% | −0.04 / −0.33 / −0.67% |
| grow0 | −8.4 / −11.8 / −14.9% | +0.18 / +0.06 / −0.10% | +0.01 / −0.21 / −0.47% |

grow0 keeps about three quarters of the history's flicker reduction with no single-frame cost: the per-frame loss of
the shipping history was the lag, not the stabilisation. Moving segments and the video metrics are pending.

## H3 Motion-compensated history by integer tile matching (screening; rejected)

`_p20_tilematch.py` (`claude_p20_tilematch.json`; the 12 moving segments, frames 22–29): the shader's match weight
(centre sample, an upper bound on its 21-sample test) against the previous frame, mean over the 10% highest-contrast
pixels (where the added shimmer is): unaligned (P19) 0.25, best integer offset per 16×16 tile (±4 px SAD search) 0.38,
engine vectors (bicubic, the P19 oracle) 0.72, engine vectors rounded per tile 0.49. Tile matching recovers about 28%
of the oracle's gain in match weight, and the oracle itself removes only 8–12% of the moving-segment amplification at
+2.5% LPIPS (P19 H4). The remaining misalignment is subpixel (QRISP camera motion has rotation and parallax), so a
matched integer-shifted history would carry half-pixel-offset corrections exactly where the match passes. Expected
benefit ≤ 2–4% amplification at the cost of a 81-offset search per tile. **Not built.**

## H8 Fusing the gradient pre-pass into the compute path (analysis; rejected)

The pre-pass costs arithmetic, not bandwidth: P19 H12 halved its storage (RGBA16F → 8 bit) for at most 1.7% of the
compute path's time. A fused pass must recompute the pre-pass over the tile's apron: the tangent taps reach ±3 px
(band term) plus one bilinear neighbour, so a 16×16 tile needs the pre-pass on 24×24 = 576 pixels (2.25× its
arithmetic), and the pre-pass's own 5×5 window widens the luma tile to 28×28 (the full five-pixel source apron at
2 + 3). The bilinear tangent taps would become four shared-memory reads and a manual blend each. The saving (one
RGBA16F write and its cached reads) is bounded by the 1.7% measured; the added arithmetic exceeds it. **Not built.**

## H4 Crossing textures and the tangent detail term

**Ablation** (`_p20_crossing.py`, `claude_p20_crossing_notd.json`; frozen independent set, 24 Kodak + 24 Urban100,
pixel path, Strength 0.8–3.2, matched g_mid; B = `X_TDETAIL=0` vs P19). LPIPS / DISTS / detail RMSE change without the
term (negative = the term costs quality):

| degradation | Kodak g 1.35 / 1.45 | Urban100 g 1.35 / 1.45 |
|---|---|---|
| gauss0.9 (mild blur) | −4.6 / −6.2% LPIPS, −3.1 / −3.7% DISTS | −2.1 / −3.0%, −1.2 / −1.5% |
| gauss1.4 | −0.1 / −0.2% (term faded out: region reads very soft) | 0.0% |
| taa8 | +1.5% / –, DISTS +3.5% | +13.2%, DISTS +11.8% |
| lanczos70_bicubic | +4.5% | +20.1%, DISTS +14.2% |
| area50_bicubic | −2.8 / −1.2%, DISTS +2.4 / +3.3% | +0.7%, DISTS +2.8% |

At g 1.25 (the term only starting to ramp in) every difference is ≤ 0.7% except Lanczos Urban100 (+5.5%). **Reading:**
the W25 loss is real on natural fine texture (mild blur), not only on the synthetic plaid; on TAA-resolved and
interpolated input the term is worth far more (it removes interpolation and aliasing residue along edges). Removing
it is rejected. **Next:** narrow it to clean edges (coherence⁸ / coherence¹⁶ instead of coherence⁴, `X_TDPOW`).

**H1b stronger history with growth following** (`claude_p20_temporal_still_grow2.json`, summary
`claude_p20_temporal_summary_grow2.json`; still, vs P19 spatial at g_mid 1.10 / 1.15 / 1.25): grow0 at Stability 1.0
(`grow0s1`): amplification −9.9 / −13.7 / −16.9%, LPIPS +0.25 / +0.05 / −0.21%, DISTS −0.02 / −0.33 / −0.59%;
grow0 with twice the radius (`X_RADIUS=200`): −8.4 / −12.1 / −16.3%, LPIPS +0.18 / +0.07 / −0.04% (little over grow0).
With the lag gone, the longer half-life (Stability 1.0) recovers most of P19 T's stability without its single-frame
cost. Candidate: grow0 at Stability 1.0 (moving check `claude_p20_temporal_moving_grow0s1.json`).

**H4 coherence power** (`claude_p20_crossing_tdp8.json`, `_tdp16.json`; B vs P19): coherence⁸ mild blur Kodak
−1.8 / −2.4% LPIPS at g 1.35 / 1.45, Urban100 −0.8 / −1.2%; Lanczos Urban100 +0.9 / +3.4% (g 1.25 / 1.35), TAA Urban100
+1.5% (g 1.35). Coherence¹⁶: −3.0 / −4.1% and +2.0 / +7.4%. Both move along the ablation's trade-off rather than
separating texture from residue (coherence is high for both). **Rejected.**

**H4 regional softness as the cue** (`$TEMP` screening, from `claude_p20_crossing_notd.json`): mean regional softness
m / near-Nyquist-to-mid energy of the input: gauss0.9 1.54 / 0.06 (term costs 4.2% at S 2), taa8 0.97 / 0.22 (+9.7%),
lanczos70 0.87 / 0.25 (+11.9%), area50 1.43 / 0.07 (−0.7%), gauss1.4 1.90 / 0.02 (0, faded). The term helps where the
input reads sharp and carries near-Nyquist residue and hurts where it reads soft; P19 fades it out only between m 1.2
and 1.6. Per image the correlation is weak (−0.09), so it is tested, not assumed: fade 1.1–1.4 (`X_FADE0/1`) vs P19 on
splat_dev, srgd_test, bsds_val, fh6_dev, qrisp_train (`_p20_sets.py`, `claude_p20_sets_fade1114.json`) and on the
independent set (`claude_p20_crossing_fade1114.json`). P17 S2 chose 1.2–1.6 at g 1.15 / 1.25 for the splat gain
(1.0–1.2 kept −1.3% of P17f's −4.4% there); the W25 loss is at g ≥ 1.35, which S2 did not measure.

**H4 fade 1.1–1.4 result** (B vs P19, matched g_mid): independent set (`claude_p20_crossing_fade1114.json`) mild blur
Kodak −2.6 / −3.5% LPIPS (g 1.35 / 1.45), Urban100 −1.4 / −2.0%; Lanczos Urban100 +0.5 / +1.6% (g 1.25 / 1.35); TAA
Urban100 +0.7 / +3.3%; area50 DISTS +1.5 to +2.1%. splat_dev (`claude_p20_sets_fade1114.json`, 16 tiles): +0.74 / +2.14 /
+2.16% LPIPS at g 1.25 / 1.35 / 1.45 (identical at 1.15). Splat renders read soft too, so the earlier fade moves the loss
from natural texture to splats and TAA content. Run stopped after splat_dev (the remaining sets cannot remove that
loss). **Rejected.**

**H4 conclusion:** confirmed on real photographs (mild blur, g ≥ 1.35), not only the plaid; every tested narrowing
(coherence⁸ / ¹⁶, earlier softness fade) moves along one trade-off between natural fine texture and TAA / interpolated /
splat content, because the term's local and regional cues (coherence, softness) are the same for both. P19 is kept;
W25 stays a documented trade-off, now with real-image numbers. A separating cue would need information the shader
does not see (the upscaler's identity or sample pattern).

**H1a moving-segment result** (`claude_p20_temporal_moving_grow.json`, summary `claude_p20_temporal_summary_moving.json`;
12 segments, vs P19 spatial at g_mid 1.10 / 1.15 / 1.25): grow0 amplification −0.5 / −0.6 / −0.8% (P19 T −0.5 / −0.6 /
−0.7%), LPIPS +0.06 / +0.08 / +0.08% (P19 T +0.09 / +0.09 / +0.05%), DISTS −0.05 / −0.11 / −0.11%; colour amplification
equal. grow25 within 0.02 points of grow0. In motion the match rejects the history as before (no regression); on the
stop-start segment ScifiBaseStartStop/0016 (S 0.8) grow0 has amplification 1.271 vs P19 1.314 at LPIPS 0.1903 vs 0.1906,
where P19 T lags (0.1931). Trails: grow0 only lowers the history weight, so each frame's output is at least as close to
the spatial correction as P19 T's for the same history (|out − d| ≤ w·radius with a smaller or equal w).

**H1b moving check of Stability 1.0** (`claude_p20_temporal_moving_grow0s1.json`, summary
`claude_p20_temporal_summary_moving_s1.json`): grow0s1 amplification −0.5 / −0.8 / −0.9%, LPIPS +0.08 / +0.11 / +0.12%,
DISTS −0.06 / −0.14 / −0.12% vs P19 (grow0 at 0.65: −0.5 / −0.6 / −0.8%, +0.06 / +0.08 / +0.08%). **Decision:** the
Stability default stays 0.65 (about 2 points less still-camera reduction than 1.0, slightly lower moving LPIPS, and the
ghost check below is at 0.65); 1.0 remains available on the slider.

**Ghost / trail check** (`_p20_ghost.py` = `_p18_ghost.py` with its own crop folder; `claude_p20_ghost.json`; Stability
0.65; trail = |temporal − own compute output|, codes; "P18 T" in the file = P19): FH6 pair, disocclusion mean / p99
0.032 / 0.62 → 0.020 / 0.43 (S 0.8), 0.044 / 0.89 → 0.027 / 0.64 (S 2.0); subpixel pan mean 0.190 → 0.129 (S 0.8), 0.268 → 0.143 (S 2.0); scene
cut identical (mean 0.000, max 0.5–0.8). Dawnwalker pair: disocclusion 0.021 / 0.35 → 0.014 / 0.28 (S 0.8), 0.029 / 0.54 →
0.019 / 0.42 (S 2.0); pan 0.214 → 0.145, 0.324 → 0.185; cut max 0.6 → 0.4–0.5. grow0 lowers every trail measure (it only lowers the history weight).

**H7 result** (`claude_p20_hdr_chroma.json`, B = `X_HDRCHROMA=1` vs A = P19, 6 sets, S 0.8 / 1.6, pixel path): no
non-finite output; HDR output closer to the SDR output (dev_sdr lower on 4 sets, e.g. gameir HDR10 0.287 → 0.276 at
S 0.8). LPIPS / DISTS: SRGD −0.4 / −0.6% (HDR10), −0.6 / −0.9% (HLG), −0.6 / −1.0% (scRGB) LPIPS; the other five sets
within ±0.12%. Colour-difference RMSE vs the reference **rises**: gameir +2.0 / +3.8% (HDR10), SRGD +0.7 / +1.5%, qrisp
and arm_nss +0.0–0.6%, fh6 and dev unchanged. **SDR control** (`_p20_sdrchroma.py`, `claude_p20_sdrchroma.json`: P19 vs
P19 with its SDR chroma term off, same tiles): the SDR term has the same colour-RMSE profile (gameir +2.6 / +4.7%, qrisp
and arm_nss +0.1–0.6%) except SRGD, where it lowers it (−0.3 / −0.1%) with a larger LPIPS gain (−1.0 / −1.7%). So the
pre-registration's premise ("as the term does in SDR") was wrong, and HDR is weaker than SDR on the one set that gains.
**Decision: not adopted** (the pre-registered rule fails on colour RMSE; changing it after the run would fit it to the
data). The research switch stays in `AcuityP20x.fx`. Limitation: HDR keeps luma-only restoration, as in P19.

## H9 Temporal history access: 3-texel apron (adopted)

The history match's 3 px cross (4 current + 4 previous luma) was fetched from textures per pixel in P19. With a 22×22
tile in temporal mode (`_ACUITY_APRON` 3; spatial and compute paths keep 20×20) both come from shared memory; the fill
loop stays at two passes per thread (484 ≤ 512). Bit-exact (`_p20_parity.py`: candidate vs `AcuityP20v_grow0a3.fx`,
compute and temporal max |diff| 0). Timing (`_p20_time.py`, interleaved D3D11, RTX 5070, median of 9; `claude_p20_time.json`,
`_perf.json`; P20a2 = the same candidate without the apron): normal mode temporal −2.3 to −7.7% vs P19 (P20a2 −1.0 to
+0.9%), pixel and compute within ±0.5% (one +1.2% pixel outlier at 1080p soft, the pixel path is unchanged code);
Performance Mode temporal −0.7 to +1.5% (P20a2 −1.5 to +1.0%), pixel and compute within ±1%.

## Temporal mode as the default (adopted)

Reasons: the spatial path's still-camera shimmer is W27 (more than AdaptiveSharpen / LumaSharpen at matched intensity);
with H1's growth rule the temporal mode costs no measurable single-frame quality (still LPIPS −0.10 to +0.18%, moving
+0.06 to +0.08% vs spatial), lowers still-camera amplification 8–15% and lowers every synthetic trail. Compatibility:
D3D9 / D3D10 and Lite fall back to the spatial path (`_ACUITY_HISTORY` needs `_ACUITY_CAN_COMPUTE`), and
`ACUITY_TEMPORAL=0` restores P19's default. Cost (SDR, sharp tile): default path 0.158 → 0.187 ms at 1080p and 0.694 →
0.834 ms at 4K in normal mode (+18 / +20%), 0.153 → 0.167 and 0.699 → 0.759 ms in Performance Mode (+9%); two R32U
history textures plus tile stamps (15.94 MiB at 1080p, 63.78 MiB at 4K, METHOD.md). Stability default stays 0.65 (H1b).
Limitations: the history assumes one Acuity pass per presented frame; with frame generation the effect runs on whatever
frames ReShade processes, as before. Motion is not compensated (H3); a moving camera falls back to the spatial result.

## H10 Temporal HUD cue (screening; rejected)

**Idea.** With the history on by default, a HUD composited after upscaling is bit-identical from frame to frame while
the scene changes; flag pixels with ≥ k static texels in their 3×3 when ≥ f0 of their 16×16 tile changed, and lower the
correction there (W16 needs a cue a single frame cannot give). **Screening** (`_p20_hudcue.py`,
`claude_p20_hudcue.json`; _w1_hud.py's synthetic HUD over the 3 still and 12 moving QRISP TAAU segments; HUD zone
recall vs scene false positives on active scene pixels): still segments k1 f0.25 recall 0.8–58% at 37–80% false
positives, k3 0.8–49% at 30–53%; moving k3 f0.25 recall 6–46% at 1.1–25% (ScifiBaseStartStop/0016 39% at 25%), k5 f0.5
2–20% at 0.1–6.7%. The simulated TAAU converges on a still camera, so static scene texels are as common as static HUD
texels; the HUD's alpha-blended fringe and 50% panel change with the scene, so recall stays low in motion. **Rejected:**
no setting finds most of the HUD without flagging a large share of the active scene. W16 keeps its single-frame limit
(a UI mask such as UIMask.fx).

**H1 video metrics** (`_p20_video.py`, `claude_p20_video_still2.json`, ColorVideoVDP JOD / CGVQM-5 at matched g_mid 1.15 /
1.25, 3 still segments): grow0 vs P19 spatial −0.0026 to −0.0003 JOD and −0.09 to +0.16 CGVQM (P19 T −0.0018 to +0.0022,
−0.06 to +0.21; sharpening itself +0.03 to +0.08 JOD over the input). The video metrics do not separate the series.

## Decision (2026-12-08)

Production `Acuity.fx` = **P20** `c9ff4cc86da31e99563f1e77f1b893d9eb929104fbb555723f690bc610f75349` (frozen as
`bench/baselines/AcuityP20.fx`): P19 + H1 growing-correction rule + temporal mode by default + H9 3-texel apron. Everything
else rejected or kept as P19 with the evidence above. Holistic reading: P20 equals P19 on every single frame (bit-exact
spatial paths) and improves the default's temporal behaviour (still-camera shimmer −8 to −15% at equal LPIPS / DISTS,
history lag removed, lower trails) at +0.03 ms (1080p) / +0.14 ms (4K) in normal mode. It does not improve single-frame
restoration; the spatial items investigated (crossing textures, limiter / HUD, HDR chroma) found no change that did not
trade one deficiency for another.

## H11 Quality at equal shimmer (re-analysis of the H1 sweeps; no new runs)

At matched mid-band gain P20's default and P19's have the same single-frame quality; the question here is the other
axis of the trade-off: how much restoration each allows for the same still-camera shimmer. From the Strength sweeps
(S 0.3–3.2) in `claude_p20_temporal_still_grow2.json` / `_moving_grow.json`, LPIPS / DISTS / Strength interpolated per
segment at equal frame-difference amplification, P20 (grow0, temporal) vs P19 (spatial default):

| Amplification | Still (3 segments): LPIPS / DISTS, Strength | Moving (12): LPIPS / DISTS |
|---|---|---|
| 1.20 | −7.3% (−12.4 to −2.7) / −3.9%, S 0.53 → 0.76 | −0.20% / −0.18% |
| 1.30 | −8.1% (−17.9 to −1.0) / −4.0%, S 0.73 → 1.04 | −0.22% / −0.19% |
| 1.45 | −8.6% (−21.1 to −0.2) / −5.4%, S 1.03 → 1.55 | −0.21% / −0.18% |

Reading: on a still camera the temporal default buys 40–50% more Strength for the same shimmer, which these soft TAAU
frames turn into 7–9% lower LPIPS (they still gain from sharpening at S 1.5); in motion the history is rejected and the
two are equal (moving worst segment +0.04%). Only 3 still segments, with a wide spread. The default Strength is not
raised: that would move the moving-camera and single-frame artefact operating point (overshoot and halo grow with
Strength) away from the validated one; the gain is available on the slider.

## H12 High-strength limiter: SPg with the softness gate (screening; rejected)

**Check of the P17 rejection first:** P17's SPg failed on `out_of_range` (+7.6–8.0% at g_mid 1.25). That metric is the
excess over the **reference's** 3×3 range (`restoration_metrics.py`), i.e. real overshoot, not legitimate peak recovery
beyond the blurred input's range, so the rejection stands as measured.

**Hypothesis:** the overshoot came from already-resolved peaks in sharp regions; P19's soft-peak allowance is gated by
regional softness for that reason, SPg was not. **Variant** `X_SPG=100` (bounds × (1 + max(S/0.8 − 1, 0) · softness gate
· peak gate), per side), control `X_SPGSOFT=0` (P17's ungated SPg). **Screening** (`_p20_sets.py` with oor added;
`claude_p20_sets_spg.json`, `_spgnos.json`; 16 tiles each of dev, fh6_dev, gameir_train, qrisp_train, splat_dev; B vs
P19 at matched g_mid):

| Set | gated SPg: LPIPS / DISTS / oor | ungated: LPIPS / DISTS / oor |
|---|---|---|
| dev g1.25 / 1.35 | −0.26 / −2.61%, −1.7 / −9.2%, +1.9 / +2.9% | +0.16 / −1.43%, −2.8 / −11.5%, +3.4 / +3.5% |
| fh6_dev g1.25 | −0.04%, −0.23%, −0.0% | +0.01%, −0.70%, +0.5% |
| gameir_train g1.25–1.45 | +0.07 to +0.17%, −0.29 to +0.10%, +0.2 to +1.0% | same within 0.04 |
| qrisp_train g1.15–1.35 | −0.02 to −1.20%, −0.01 to +0.24%, +0.1 to +3.7% | same within 0.1 |
| splat_dev g1.15–1.45 | −0.08 to +0.12%, −0.03 to −1.95%, +0.1 to +4.7% | same within 0.02 |

Reading: nothing at the default intensity; at strong settings the gain is concentrated on the synthetic-blur photographs
(dev) and QRISP LPIPS, while overshoot against the reference rises 1–5% everywhere it acts and the game-render sets gain
nothing perceptual. The softness gate halves the dev overshoot excess but changes nothing elsewhere. **Rejected** (more
real overshoot for a gain on one family; the goal forbids trading one deficiency for another). W10 stays a documented
limit.

## H13 Tangent detail term only on edge lines (oracle + screening; rejected)

**Oracle** (`_p20_tdoracle.py`, `claude_p20_tdoracle.json`, `_tdoracle2.json`; P19 vs `X_TDETAIL=0` on the H4 mosaic,
S 2.0 / 3.2, per-pixel squared error vs the reference): the term's effect splits by **degradation**, not by source: it
raises error on mild Gaussian blur for both Kodak and Urban100 (+0.7 to +2.0%) and lowers it on TAA and Lanczos for both
(Urban100 −4.4 to −7.3%). Of the tested input cues (coherence, minor eigenvalue / variance, along-tangent / across second
differences, 5×5 range, centre-vs-window gradient energy), the edge-line cue did best: keeping the term only where the
centre gradient energy exceeds the window mean removes 35–57% of the blur harm, adds to the TAA gain and keeps ~80% of
the Lanczos gain. A main-pass version from the 13 taps the shader already reads (centre vs the 5-point cross, ramp
0.6 → 1.2) matches the window cue.

**Screening** (`X_TDEDGE=1`, `_p20_crossing.py`, `claude_p20_crossing_tdedge.json`, B vs P19 at matched g_mid): gauss0.9
Kodak LPIPS −1.26 / −1.73% (g 1.35 / 1.45), Urban100 −0.56 / −0.82%; gauss1.4 equal; but Lanczos Urban100 +1.45 / +7.47%
(detail RMSE +0.33 / +1.74), Lanczos Kodak +1.39% at 1.35, TAA Urban100 +2.56% at 1.35, area50 DISTS +0.3 to +1.1%. The
per-pixel squared-error oracle did not predict the matched-intensity result (matching moves Strength, and LPIPS weighs
the along-edge structure the term cleans). **Rejected:** it recovers about a quarter of the H4 Kodak loss at the cost of
the upscaled-content gain the term exists for. W25 stays a trade-off.

## H14 Near-Nyquist residue as the tangent-detail cue (measurement; rejected without a shader run)

H4 noted that the term helps where the input carries near-Nyquist residue. Residue ratio spec_power(0.35–0.50) /
spec_power(0.10–0.30) of the input luma, median (p10–p90): independent set gauss0.9 0.003 (term hurts), area50 0.005,
gauss1.4 0.000, taa8 0.050, lanczos70 0.063 (term helps); but splat_dev 0.007 (0.006–0.010) and gameir_train 0.004
(0.003–0.011), where the term helps (P17 S2: −4.4% on splats) or is the real-game Lanczos case, sit with the Gaussian
blur; fh6_dev 0.047, qrisp_train 0.031, dev 0.059, srgd_test 0.013. A residue gate would remove the term from splat and
GameIR content, so it separates the synthetic degradations but not the content the term is for. Not built.

## H15 Tangent detail reach 1 px instead of 2 px (screening; rejected)

A grating of period 4 px across the tangent keeps 20% of its detail under P19's ±2 px taps but 60% under ±1 px taps,
so a shorter reach might spare crossing textures (H4 did not vary the reach). `X_TDREACH=100`, `_p20_crossing.py`,
`claude_p20_crossing_tdr1.json`, B vs P19 at matched g_mid: gauss0.9 Kodak LPIPS −1.04 / −1.31% (g 1.35 / 1.45), Urban100
−0.17 / −0.20%; gauss1.4 equal; Lanczos Urban100 +1.47 / +3.57% (g 1.25 / 1.35), Lanczos Kodak +1.42% (1.35); TAA Kodak
+0.74% LPIPS / +2.64% DISTS (1.35); area50 +0.08 to +1.18% LPIPS. **Rejected:** the same trade as H13 (the along-edge
variation the long taps remove on upscaled content has periods short enough that 1 px taps miss it).
With H4, H13, H14 and H15 every tested way to spare crossing textures (coherence power, softness fade, edge-line gate,
near-Nyquist residue, reach) moves the loss to upscaled or TAA content: the term's two effects are not separable with the
local cues available in a single frame. W25 stays a documented trade-off.

## H16 Stability-adaptive strength (rejected on existing data)

Idea: raise the effective Strength where the history has matched for several frames (still camera), cashing in H11's
equal-shimmer gain at the default. Single-frame LPIPS of P19 vs Strength (`claude_p20_sets_spg.json`, A rows, 16 tiles):
S 0.8 → 1.2 gains on soft upscaled content (qrisp_train 0.1468 → 0.1329, gameir_train 0.1754 → 0.1671) but loses on sharp
content (fh6_dev 0.1369 → 0.1398, dev 0.0617 → 0.0656, splat_dev 0.0817 → 0.1009), with overshoot vs reference up on
every set (e.g. fh6 2.96 → 3.15). A history-driven boost would therefore over-sharpen still shots of sharp games; the
content dependence is the regional-softness question `ACUITY_ADAPTIVE=2` already addresses. Not built.

## H17 Still-camera shimmer on high-contrast edges only (measurement)

Goal item 1 names high-contrast edges; H1 measured whole frames. `P18_EDGEMASK=0.1` (`_p18_temporal.py`, default off)
restricts the flicker mask to pixels within 1 px of an input edge with central-difference gradient > 0.1 (ScifiBase
7.9% of pixels, SunTemple/0012 5.0%, SunTemple/0032 0.09%). `claude_p20_temporal_still_edges.json`,
`claude_p20_summary_still_edges.json` (3 still segments, matched g_mid; LPIPS/DISTS are whole-frame): P20 vs P19 edge
amplification −8.3 / −11.5 / −13.2% at g 1.10 / 1.15 / 1.25 (whole frame −8.4 / −11.8 / −14.9%), colour −0.2%, LPIPS
+0.18 / +0.06 / −0.10%; P19 T −10.5 / −14.4 / −16.9% at LPIPS +1.0 to +1.2%. The growing-correction rule keeps most of
P19 T's edge stabilisation without its softening; edge shimmer falls about as much as the frame average.
