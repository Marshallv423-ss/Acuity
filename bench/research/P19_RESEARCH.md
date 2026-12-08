# P19: limitations review of P18 (spatial restoration, compute integration, temporal stabilization)

Goal (owner, 2026-12-07): investigate the listed potential limitations of P18 as hypotheses, establish their practical significance with measurements before changing anything, correct only confirmed deficiencies with the least disruptive effective approach, and document confirmed, rejected and uncertain items. Baselines stay reproducible: P16 `bench/baselines/AcuityP16.fx` (`210713ee…`), P17 `bench/baselines/AcuityP17.fx` (`622da3e9…`), P18 `bench/baselines/AcuityP18.fx` (`a56e2308…` = production at the start of this cycle). Owner constraints carried over: no motion-vector add-on route, no owner captures; evaluate holistically (no single numeric threshold decides).

## Plan (written before any P19 measurement)

Test instrument: an experimental copy `bench/experimental/AcuityP19x.fx` with research defines that ablate or vary one mechanism at a time (default = P18 bit-exact), run natively through `gpu/gpurun_p18.exe`. Data, all already on disk (no owner material): QRISP TAAU sequences with engine motion vectors and supersampled references (10 train scenes, still and moving segments), FH6 FSR 4 and Dawnwalker DLSS crops, Kodak/Urban100/BSDS photographs, plus synthetic sequences built for each hypothesis (rotating and translating edges, moving textures, noise-only and gradient sequences, HDR ramps). Metrics: frame-to-frame amplification (luma and colour, warped along engine motion), correction trail |temporal − own spatial|, LPIPS/DISTS vs reference, detail RMSE, overshoot, colour error (ΔE ITP / hue angle, luma leakage), precision error in codes, D3D11 timestamps, RGA ISA.

A hypothesis is **confirmed** when the effect is measurable on real or realistic content, is attributable to the named mechanism (ablation), and matters next to P17 spatial / P16 temporal behaviour; **rejected** when the effect is absent or negligible; **uncertain** when data cannot separate it. Fixes are kept only if they remove the confirmed effect without a quality, stability or cost regression elsewhere.

| # | Hypothesis | Test |
|---|---|---|
| H1 | The 9-sample history match (centre, 1 px and 2 px crosses) misses changes at diagonals and at 3–4 px that alter the P18 correction | Synthetic: changes placed at each offset (diagonal 1–2, axial 3–4) with the match off-set; real: moving QRISP segments, correction trail with match variants (+diagonals, +3 px), and the fraction of accepted-history pixels whose own spatial correction changed by > the history radius |
| H2 | History rejection ignores changes in tensor orientation/coherence, shock side, regional softness, noise floor, confidence | Synthetic rotation of an edge in place (luma at the 9 samples nearly unchanged, orientation changes), softness/noise steps between frames; measure trail vs a variant that also rejects on the change of the stored correction's inputs |
| H3 | Ghosting, disocclusion trails, flicker, shimmer, motion-dependent sharpening | Real moving segments: amplification and sharpening gain (g_mid) per motion-speed bin, temporal vs spatial; synthetic pans at 0.25–4 px/frame |
| H4 | No motion-compensated reprojection limits stabilization | Oracle: reproject history with engine motion vectors in a harness variant; benefit on moving segments bounds what any reprojection could give; then a cheap colour-only estimate (if the oracle gain is material) |
| H5 | Spatial-only chroma causes temporal colour instability; chroma stabilization would help | Colour-difference amplification (still and warped moving) for P18 T vs P17 spatial and P16; chroma term ablation; a stabilized-chroma variant only if instability is confirmed |
| H6 | fp16 correction/history precision costs accuracy (gradients, HDR, CS vs PS) | fp32-history variant vs production on smooth ramps (SDR 8/10-bit, scRGB, PQ, HLG), real frames; banding metric (histogram of output steps) |
| H7 | Chroma term amplifies chroma noise; weak interaction with grain/fine-pattern protection and the regional noise estimate | Noise-only and noisy-texture inputs at several chroma noise levels; chroma gain on noise vs on real colour edges, with and without the term |
| H8 | Component-wise chroma limiting leaks luminance, shifts hue | Measure luma change caused by the chroma term (Y(out) − Y(luma-only out)), hue-angle and ΔE ITP error vs reference on real frames and saturated synthetic edges |
| H9 | Discontinuous shock-side decision is temporally unstable | Subpixel pans of edges / curves: per-frame shock-side flips and their contribution to amplification (ablate the shock step) |
| H10 | Tangent band + shock exceed their individual bounds; is the final limiter effective | Distribution of the combined band term vs the caps; overshoot / halo probes (`edge_stats`) with each term ablated and combined; worst-case synthetic |
| H11 | Tangent smoothing removes legitimate texture | Texture panels (gratings at angles, stochastic textures) and real photographs: texture_db, detail RMSE vs reference with each tangent term ablated |
| H12 | Shared memory, intermediate storage, bandwidth, register pressure | RGA (VGPRs, LDS, occupancy), `_time_breakdown`-style per-pass timing, pre-pass format (RGBA16F) cost, Performance Mode; candidate optimizations only if bit-exact or quality-neutral |
| H13 | Anything else found on the way | Recorded as found |

## Results

Scripts: `_p19.py` (variant builder and native runner), `_p19_synth.py` (synthetic temporal events), `_p19_spatial.py`
(spatial tests h6–h13), `_p19_soft_parity.py`. Results: `claude_p19_synth.json`, `claude_p19_spatial.json`,
`claude_p19_soft_parity.json`, `claude_p19_parity_p17j.json`, `claude_p19_gpu_validation_t0.json`.
Research switches in `AcuityP19x.fx` (defaults = P18 bit-exact): `X_SHOCK`, `X_TBAND`, `X_TDETAIL`, `X_CHROMA`,
`X_MATCH` (1 = 1 px cross, 2 = P18, 3 = + 1 px diagonals, 4 = + diagonals + 3 px cross, 5 = + 3 px cross), `X_EXACT`
(fp32 correction on the compute path), `X_SCRGB` (scRGB apply), `X_CSUP` (chroma grain support), `X_DBG` (debug view shows coherence / shock side).

Synthetic temporal events (`_p19_synth.py`, built from the FH6 and Dawnwalker 8-bit crops, 20 frames, history from
frame 0, Strength 0.8 and 2.0): pans at 0.25/1/2/4 px per frame, an edge rotating 1.5° per frame, a thin line moving
diagonally, a moving opaque occluder (disocclusion), a softness step, an exposure ramp, per-frame noise, a curved edge
drifting 0.2 px per frame. Trail = |temporal − own spatial| on the pixels the event changed in the last 4 frames.

### Confirmed and corrected

**H13a (found on the way; pre-dates P16): scRGB colour shift.** The scRGB apply added one luminance shift equally to R, G
and B. On saturated colours this pushes the small channels below 0. FH6 dev frames linearized to scRGB (paper white 1 and
3): 0.24–0.35% of pixels get a negative channel (often larger than the pixel's luminance), the chromaticity change
|Δu′v′| reaches p99 0.015–0.027 and p99.9 0.07–0.13, against p99 0.005–0.009 / p99.9 0.018–0.030 for the SDR path on
the same frames; mean |Δu′v′| to the reference rises from 0.0057 (input) to 0.0060–0.0066. Candidates (`h13_scrgb_fix`,
`h13_scrgb_cap`):
- SDR rule (no channel pushed below 0): removes the negatives, p99.9 |Δu′v′| only 0.058–0.083 (brightening still
  desaturates).
- Luminance gain: chromaticity kept exactly (|Δu′v′| ~1e-8), luma RMSE / band RMSE / luma change identical to P18 to
  4 digits, mean |Δu′v′| to the reference = the input's. A pure gain can be very large on near-black pixels.
- **Adopted: luminance gain capped at 2×, the rest of the luminance change added equally** (as before). No negative
  channels, |Δu′v′| ~1e-8, luminance result identical; colour noise on a dark scene (×0.02, noise 5e-4) +0.9% / +2.1%
  at Strength 0.8 / 2.0 (luma noise unchanged), the same behaviour as HDR10's gain. A first form left float residue
  (−1.7e-8 on 0.16% of pixels); `max(…, 0)` on the remainder removes it.

**H7 (partly confirmed): the chroma term ignores Grain protection and the noise floor.** The chroma term is active only
where the region reads soft (m > 1): on sharp FH6 frames it never acts. On FH6 blurred to TAA softness (σ 1.0 / 1.5)
plus Gaussian RGB noise, colour-noise gain over all pixels is 1.03 / 1.12 at Strength 0.8 / 2.0 (σ 1 code), 1.008 /
1.037 (σ 2), 1.002 / 1.010 (σ 4); only 3–9% of pixels are active, so on those the gain is about 2× at Strength 2, as
for luma (luma gain 1.98). Grain protection 0.5 cuts luma noise gain to 1.06 but leaves colour noise gain at 1.12: the
luma term's grain support (edge² / (edge² + threshold²), threshold = Grain protection raised to the regional noise floor)
was never applied to the chroma term. **Correction:** the same support on the chroma term, edge from the colour
differences' axial slopes (largest channel). Result (`h7_csup`): with Grain protection 0.5 colour noise gain 1.132 →
1.014 (S2, σ1), 1.037 → 1.004 (σ2); at Grain protection 0 (default) unchanged within 0.3%; colour error on clean soft
FH6 and on saturated colour edges unchanged (ΔE, hue, colour-difference RMSE equal to 4 digits). Its effect on soft
SRGD tiles: ≤ 0.24 code at Grain protection 0, up to 3.5 codes at 0.05 (`claude_p19_soft_parity.json`).

**H1 / H2 / H3 (confirmed): the history match misses changes the correction depends on.** P18 matches 13 luma samples
(centre, 1 px and 2 px crosses); the correction also reads the 1 px diagonals and, through the tangent band term's
±3 px pre-pass taps, the 3 px cross. Evidence (trail = |temporal − own spatial|, codes):
- Synthetic events (`claude_p19_synth.json`, FH6 and Dawnwalker, Strength 0.8 / 2.0): a thin line moving 1 px right + 1 px
  down per frame leaves a P18 trail of p99 2.0–3.4 codes for about 4 frames (P16 4.6–5.2); `noTband` removes it.
  Matching the 3 px cross removes it (M5, M4: p99 0.00); the 1 px diagonals alone (M3) do not.
- Sparse moving sparkles (`claude_p19_blind.json`, see H2): where only a 3 px cross neighbour changed, P18 keeps the old
  correction at mean 0.12 / p99 2.4 codes (FH6, S0.8) and 0.17 / 3.2 (S2), against P16's 0.03 / 0.5 (`noTband` 0.02 /
  0.3): a P18 regression from the tangent band reach. Where only a diagonal neighbour changed, mean 0.29–0.53 / p99
  3.2–6.3 codes in every version (pre-dates P16). Both are the ghost of a moving particle, glint or thin line.
- M4 (+ 1 px diagonals from the shared tile, + 3 px cross from the back buffer and the history texture) removes both
  sparkle classes (p99 0.00), lowers the other trails (pans p99 −4 to −92%, disocclusion −33 to −40%, softness step −25
  to −93%, noise trail mean −8 to −10%) and changes luma flicker reduction on noise by ≤ 0.5 point (0.898 → 0.903). M5
  removes the line but leaves the diagonal class and more of the other trails (Dawnwalker softness step p99 0.30–0.54
  vs M4 0.03–0.05).
- Real sequences, final production vs P18 (`claude_p19final_temporal_summary.json` vs `claude_p19m4_temporal_summary.json`'s
  `AcuityP18w T`; 3 still + 12 moving QRISP TAAU segments, matched g_mid 1.10 / 1.15 / 1.25, relative to P17 spatial):
  still amplification −11.4 / −15.7 / −19.3% (P18 −12.0 / −16.6 / −20.6%), LPIPS +1.06 / +1.17 / +1.02% (P18 +1.25 /
  +1.41 / +1.33%), DISTS equal, colour amplification −0.6 / −0.6 / −0.5% (P18 −0.4 / −0.4 / −0.2%); moving segments
  equal on every metric (amplification −0.4 / −0.6 / −0.7% vs −0.5 / −0.7 / −0.8%, LPIPS 0.04–0.05 point better).
  Identical to M4 on P18 (`AcuityP19x_X_MATCH4 T`): the colour corrections do not interact with the match.
  All 60 moving segments, P19 T vs P18 T directly (`_p19_moving60.py`, `claude_p19_moving60_summary.json`; the 48
  remaining segments run with those two series, plus the 12 above): at g_mid 1.10 / 1.15 / 1.25 amplification +0.06 /
  +0.09 / +0.12% (medians +0.02–0.03%), colour amplification −0.18 / −0.25 / −0.34% (P19 lower on 59, 59, 58 of 60 / 58),
  LPIPS −0.03 / −0.03 / −0.04% (lower on 56, 52, 44), DISTS equal. Moving content is unchanged.
- **Corrected (M4 in production).** First judged a trade-off (the thin-line trail alone was small and invisible in the
  real-sequence metrics); the sparkle test showed the same blind spot on a common kind of content (particles, glints,
  rain) with p99 up to 6.3 codes, one class a P18 regression. The price is about one point of still-scene
  stabilization, which buys LPIPS, and the temporal path's time (H12). Production reproduces M4 exactly on the sparkle
  test (`claude_p19_blind_final.json`); P19x `X_MATCH` stays for research.

### Rejected

- **H6 fp16 precision.** Compute path fp16 correction vs fp32 (`X_EXACT`), ramps with and without texture: max 0.004
  codes SDR, 0.008 PQ, 0.004 HLG, 0.031 scRGB (perceptual codes, Y up to ~150); pure ramps stay monotone in every space
  and path; temporal (fp16 history) on a static sequence = compute output exactly. (A first scRGB run to Y ≈ 40,000 —
  three million nits — showed up to 46 codes; that range has no real content and is kept only as a record:
  `h6_extreme_scrgb_first_run`.) Final file (wider history match; `claude_p19_final_checks.json` `fp16_final`): temporal on a static
  sequence vs compute ≤ 0.002 codes in every space (float reordering), compute vs pixel path ≤ 0.008 codes.
- **H8 chroma luma leakage / hue.** Where active, the component-wise limit leaks ≤ 0.1 code (colour edges) / ≤ 2 codes max,
  p99.9 ≤ 0.5 (soft FH6) into luma, 0.02–1.3% of the chroma change. The term lowers colour error on saturated edges
  (Oklab ΔE −10 to −14%, hue error −9 to −18%) and is nearly neutral on soft FH6 (ΔE −0.1 to −0.3%, hue error over all chromatic pixels 0 to +4.5%, colour-difference
RMSE within ±0.8%).
- **H10 combined bounds.** Output luma outside the input's 3×3 range (real frames, FH6 dev): P18 has fewer pixels over
  0.5 code and a lower p99.9 excess than P16 and than every ablation (shock off, tangent band off, both off); the terms
  do not stack past the limiter.
- **H9 shock-side flips.** Dark disc drifting 0.05 / 0.2 px per frame over FH6, Dawnwalker and grey, spatial path: RMS
  output change on the edge ring / input change 1.16–1.90 for P18 vs 1.17–1.98 for P16 (P18 lower in all 12 cases);
  the shock step adds 0–8% (noShock vs P18); p99.9 excess change is at or below P16's except FH6 at 0.05 px per frame
  (p99.9 6.3 vs 5.8 codes at S2; max jump 13.7 / 31.6 vs P16 11.0 / 27.3 codes, single pixels). Temporal history masks the rest (curve_drift trail P18 ≤ P16).
- **H5 temporal colour instability.** Colour-difference flicker of the temporal path relative to its own spatial output
  1.000 on pans, noise, exposure, disocclusion and curve drift, 1.00–1.04 on the rotating edge (P16 1.00–1.01) and
  1.00–1.19 on the moving line (P16 1.22–1.28); the chroma term (spatial, after the luma correction) adds none
  (noChroma identical to P18 on every event).
- **H2 rejection sensitivity to the correction's inputs (rejected as a separate mechanism).** An edge rotating in place
  (orientation change, luma at the matched samples changing little): trail mean ≤ 0.002, p99 0.02 codes for every
  variant. Softness step: trail p99 0.4–1.7 codes (P16 0.8–2.2). Exposure ramp: all variants equal. Coherence, shock
  curvature and slope-overlap confidence (`_p19_blind.py`, `claude_p19_blind.json`): sparse 1 px sparkles (±40 codes,
  density 1/150, new positions every frame) over the FH6 and Dawnwalker crops change those inputs while the 13 matched
  samples of nearby pixels stay unchanged; pixels are grouped by the nearest changed offset. Ablations show where the
  missed changes act: the shock step adds 0.01–0.02 codes mean at the (1,2) / (2,2) offsets, the tangent detail term
  nothing measurable, the tangent band term all of the excess at the 3 px cross (below). Rejecting on the stored inputs
  is not needed; what matters is the match reach (H1, corrected).
  Noise estimate (`_p19_final_checks.py`, `claude_p19_final_checks.json`): from frame 6, per-frame noise (σ 3 codes) on
  alternate 16×16 tiles raises the regional noise floor while the other tiles stay bit-identical; on their interior
  pixels (> 3 px from noise) the correction moves 0.10–0.18 codes mean (p99 1.2–2.0) and history lags it by 0.05–0.10
  codes mean (p99 ≤ 1.1) in the first 4 frames, 0.03–0.06 after; P16, P18 and P19 equal. Negligible.
  Per input, measured directly (`_p19_inputs.py`, `claude_p19_inputs.json`): coherence, shock side and restoration
  confidence maps per frame from the shader itself (`AcuityP19x.fx` `X_DBG` = 1 / 2 / DebugView 2), on the sparkle
  sequences, over pixels whose 21 matched samples (production match) did not change. Correction change / history lag,
  mean (p99), codes, FH6 and Dawnwalker at Strength 0.8 → 2.0: coherence changed (> 0.05; 9–11% of those pixels)
  0.16–0.30 (1.5–3.9) / 0.09–0.15 (0.9–2.1); shock side flipped (~3%) 0.16–0.36 (1.6–5.1) / 0.08–0.18 (1.0–2.6);
  confidence changed (> 0.05; 2.5–3.5%) 0.24–0.61 (2.0–6.1) / 0.13–0.31 (1.2–3.1); none changed 0.04–0.07 /
  0.03–0.05. History keeps about half of these changes, its normal blend for sub-tolerance changes (not extra
  stickiness), under a stimulus far harsher than real content (new ±40-code sparkles every frame); rejecting on these
  inputs would act as a locally lower Stability. Not changed.
- **H4 reprojection.** P18 temporal reduces amplification by 13–22% on still QRISP segments but about 1% on moving ones
  (`claude_p18_temporal_summary.json`): the limitation is real. P17's M1 found QRISP camera motion has rotation and
  parallax (dense flow needed; global translation does not fit), in-shader dense flow is the costly path, and the
  motion-vector add-on is ruled out by the owner. Oracle (`_p19_reproj.py`, `claude_p19_reproj.json`; every 5th moving
  segment = 12, plus the 3 still ones): each earlier frame is warped into the last frame's coordinates with the composed
  engine motion vectors (one bicubic resample; valid fraction 0.96–1.0), so a static-pixel history becomes a perfectly
  reprojected one. Amplification temporal / compute: real 0.992 / 0.989 (Strength 0.8 / 2.0), oracle 0.922 / 0.877,
  still segments 0.844 / 0.777. So even perfect engine-vector reprojection would remove only 8–12% of the moving
  amplification (about half of what a static scene gets), and its history (resampled frames) costs LPIPS +2.5–2.6%
  against the compute output (DISTS +0.2% / −1.8%; segment means). An in-shader estimate would do worse than the oracle. No change;
  documented limitation (WEAKNESSES W24).

### Confirmed, not corrected (trade-off)

**H11 texture across a dominant orientation.** Plaid (strong grating + weak crossing grating, blurred σ 1): at
Strength ≤ 1.2 P18 = P16. Above, the tangent detail term (ramped in from Strength 1.2) restores the weak crossing
grating less: amplitude/reference 0.572 vs 0.636 (S1.6), 0.537 vs 0.685 (S2.0) for a period-4.5 grating at 90°; −0.5 to
−6.5% for period 6; still well above the input (0.38–0.59). The tangent band term has no effect on it; an isotropic
texture loses ≤ 0.5% band energy. On real FH6 dev pairs the same term lowers band-pass error (coherent 4.038 → 4.024,
RMSE 7.773 → 7.755 at S2). Kept (it is P17's validated design and wins on real content); recorded as WEAKNESSES W25.

### H12 memory, registers, performance

RGA (`claude_rti_p18.json` vs `claude_rti_p19.json`, gfx1100): no configuration uses scratch. P18 temporal compute
shader 54 / 60 VGPRs (perf / normal), 3.2 KB groupshared per 16×16 group (luma and history tiles, 20×20 each); the
heaviest full-resolution pass is the HQ pixel shader at 113 / 118 VGPRs. P19 changes: HQ pixel cost 559 → 580 (VGPRs
unchanged), apply pass 197 → 219 (+3 VGPRs, +1 fetch), scRGB pixel 876 → 887. History match (H1, final file,
`claude_rti_p19final.json`, gfx1100, perf / normal): temporal compute shader cost 337 → 374 / 398 → 435, VMEM 9 → 17 /
12 → 20, VGPRs unchanged (54 / 60), no scratch; every other entry unchanged.

Bandwidth. Unique bytes per pixel per frame (SDR, RGBA8 back buffer; the pre-pass texture is RGBA16F, 8 B: band,
detail, coherence × (cos 2a, sin 2a)): pixel path 28 B (pre-pass reads 4, writes 8; main pass reads 4 + 8, writes 4),
compute 40 B (+ history word written 4, apply pass reads 4 + 4 and writes 4), temporal 44 B (+ history read 4). At 4K
that is 232 / 332 / 365 MB per frame, a 0.35 / 0.49 / 0.54 ms floor at the RTX 5070's 672 GB/s if nothing stayed in
cache. The 4K pre-pass texture (66 MB) exceeds the L2, the 1080p one (17 MB) does not, consistent with the slightly
superlinear 4K / 1080p time ratio (pixel path 4.5, P16 3.8). Probe (`AcuityP19v_grad8.fx`, timing only: pre-pass
stored as RGBA8, 4 B, not quality-valid; `claude_timing_p19_bw.json`): 4K pixel 0.679 vs 0.691 ms (−1.7%), compute
and temporal no change, 1080p / 1440p within noise. Halving the intermediate is the most any storage change could give,
and the pre-pass plus edge-directed terms cost 0.41 ms at 4K (`ACUITY_TANGENT=0` 0.282 ms): the time is ALU and
latency, not intermediate traffic. No storage change. (The Performance Mode repeat of this probe stopped with an error
before printing; not rerun, since normal mode already bounds the gain.)

Performance Mode chroma cost. 4K pixel path +2.9 to +4.2% vs P18 over three runs (`claude_timing_p19_perf3.json`,
`_perfvar.json`, `_perfvar2.json`), 1080p / 1440p within noise. Variants (`ext/p19work/`): support removed
(`nosup`) 0.660 vs P18 0.658 ms, i.e. the whole cost; threshold a constant (`constthr`, no live register) 0.683 =
production 0.682; threshold re-derived in the branch (`recompute`) 0.681; a leaner arithmetic form (`lean`, no 0.25
scale, one add) 0.684. So the cost is the support arithmetic in the chroma branch (scattered m > 1 pixels make whole
warps run it), about 0.024 ms at 4K, Performance Mode pixel path only; no cheaper equivalent form found. Kept: it is
the H7 fix (colour noise gain 1.13 → 1.01 with Grain protection 0.5). The final run (`claude_timing_p19final_perf.json`)
shows +1.6%.

Final timing (`claude_timing_p19final.json` normal, `claude_timing_p19final_perf.json` Performance Mode; interleaved,
median of 11; P18 → P19 final, ms, 4K / 1440p / 1080p):
- normal: pixel 0.671 / 0.275 / 0.150 → 0.673 / 0.273 / 0.150; compute 0.718 / 0.278 / 0.158 → 0.724 / 0.280 / 0.158;
  temporal 0.787 / 0.330 / 0.174 → 0.838 / 0.359 / 0.187 (+6.5 / +8.7 / +7.4%, the history match's 8 extra samples,
  4 of them global fetches beyond the tile apron).
- Performance Mode: pixel 0.657 / 0.264 / 0.145 → 0.667 / 0.269 / 0.145; compute 0.686 / 0.271 / 0.151 → 0.690 /
  0.268 / 0.151; temporal 0.733 / 0.282 / 0.158 → 0.731 / 0.289 / 0.158.
The temporal cost (+0.051 ms at 4K, +0.013 ms at 1080p, normal mode only) is the price of H1; widening the shared tile
apron to 3 px would avoid the global fetches but changes the group layout for a ≤ 0.05 ms gain, not done.

### Competitor temporal line (owner request from the P17 competitor benchmark)

Moving line (`_v2_temporal.py … cmp`, `claude_v2_temporal_cmp.json`; 60 QRISP segments, 6 per scene, frame differences
warped along engine motion; amplification at matched g_mid, mean over scene groups): at g_mid 1.15 P17 HQ 1.354 (P16
1.353), LumaSharpen 1.205, AdaptiveSharpen 1.147 (6 of 10 scenes reach it), ReShade CAS 1.194 (1 scene); at 1.25 P17
1.738 (P16 1.778), AdaptiveSharpen 1.302, LumaSharpen 1.445, CAS does not reach. This line cannot separate shimmer
from restored detail (the 1080p reference moves 5.8× more than the input there, P17 calibration), so a static-camera
read was added.

Static camera (`_p19_cmp_still.py`, `claude_p19_cmp_still.json`; the 3 still QRISP segments, unwarped frame
differences, |d| < 0.03): on ScifiBaseStartStop/0011 and SunTemple/0032 the reference changes less than the input
(0.68× / 0.34×), so output change there is shimmer; SunTemple/0012's reference changes 4.2× (animated content) and does
not separate. Amplification on the two clean segments, g_mid 1.15 / 1.25:

| | ScifiBaseStartStop/0011 | SunTemple/0032 |
|---|---|---|
| Acuity spatial (P19 compute = P17 HQ) | 1.41 / 1.77 | 1.60 / 1.96 |
| LumaSharpen | 1.23 / 1.57 | 1.47 / 1.83 |
| AdaptiveSharpen | 1.17 / 1.34 | 1.21 / 1.36 |
| Acuity temporal (P19, Stability 0.65) | 1.22 / 1.49 | 1.22 / 1.41 |

CAS does not reach g_mid 1.15 on these segments; at the intensities it does reach (its maximum and half of it,
g_mid 1.05–1.14, `claude_p19_cmp_still_cas.json`) it amplifies as much as Acuity's spatial path or more (SunTemple/0032
1.56 vs 1.37, ScifiBaseStartStop/0011 1.19 vs 1.21 at its maximum), LumaSharpen slightly less, Acuity temporal least on
every segment (1.03–1.13); AdaptiveSharpen's lowest setting is already above that intensity. Reading: Acuity's spatial path adds more still-camera shimmer than
the competitors at the same mid-band gain (the P17 finding, P16 1.42 / 1.61, reproduced), while it restores better on
single frames (P17 benchmark: LPIPS 5–10% better than LumaSharpen and AdaptiveSharpen at matched intensity, CAS mostly
cannot reach it). The temporal mode brings Acuity to AdaptiveSharpen's level at the default intensity and below
LumaSharpen at both. Not a P18 regression; the P17 cycles that tried to remove it spatially (TQ, ATQ, TH) failed the
single-frame quality lines. No change; recorded as WEAKNESSES W27.

## Decision (2026-12-08)

Production `Acuity.fx` = **P19** `d63eb0ced6b6c771780afbfdcd8a42176931c162161f8f3370a6c2c1eeba2d75` (frozen as
`bench/baselines/AcuityP19.fx`): P18 + the scRGB luminance-gain apply (H13a) + the chroma term's grain support (H7) +
the wider history match (H1: 1 px diagonals and 3 px cross). Everything else in P18 is unchanged; P16 / P17 / P18 stay
reproducible in `bench/baselines/`. (An intermediate P19 without H1, `4f216bae…`, was never committed; it equals the
final file with the history-match block reverted.)

Verification of the H1 change (final file): compiles 4116 / 0 errors, D3DCompile 1372 / 0 warnings; the change sits
inside the history branch, so the pixel path is untouched and the compute path without history is identical to the
intermediate P19 (36/36 cases 0 codes, `claude_equiv_p19final_vs_p19a.json`); consistency (`claude_p19final_consistency.json`)
equal to the intermediate except Stability 0 vs compute, now max 0.004 codes, mean ~1e-9 (was 0): the history branch is
skipped at Stability 0, so this is float reordering in the larger compiled shader; sparkle test equal to M4
(`claude_p19_blind_final.json`); QRISP temporal line (`claude_p19final_temporal_summary.json`) as given under H1. Mirror parity on the final file: `candidate_gpu.py` on the `ACUITY_TANGENT=0` copy 260 / 260 rows identical to
the intermediate run, 0 over allowance (`claude_p19final_gpu_validation_t0.json`); `_p17j_parity.py` 240 / 240 entries
identical (the same 47 float-order outliers, `claude_p19final_parity_p17j.json`); RGA as under H12.

Verification of the colour changes (intermediate file, unchanged by H1): SDR real frames vs P18 max 0.0038 codes, only HQ with regional adaptation, all
other tiers / modes / debug views 0 (`claude_equiv_p19_vs_p18.json`, via `_p19_equiv.py`); `ACUITY_TANGENT=0` vs P16 in
SDR 15/15 at 0 codes (`claude_equiv_p19t0_vs_p16.json`); path consistency identical to P18's (compute vs pixel ≤ 0.062
codes = P16's own; Stability 0 = compute; `ACUITY_TANGENT=0` = P16 on compute and temporal; `claude_p19prod_consistency.json`);
`candidate_gpu.py` on the `ACUITY_TANGENT=0` copy: 245 cases within allowance, scRGB max 0.020
(`claude_p19_gpu_validation_t0.json`, mirror `SCRGB_GAIN`); `_p17j_parity.py` 47/240 over = P18's float-order outliers
(one scRGB case each way across the allowance) (`claude_p19_parity_p17j.json`); soft-tile chroma parity 0/24 over
(`claude_p19_soft_parity.json`); compiles 4116 / 0 errors, D3DCompile 1372 / 0 warnings (`claude_p19_compile.log`,
`claude_p19_warnings.log`).

Uncertainty: the scRGB evidence uses SDR game frames linearized to scRGB (no native scRGB capture); the chroma-noise
evidence uses Gaussian noise on blurred FH6 frames; the history-match decision rests on synthetic events (moving line,
sparse sparkles over real frames) and 15 QRISP TAAU segments, with no real particle-heavy capture; the reprojection
oracle uses engine vectors on 12 moving segments and bicubic warping, so its ceiling includes resampling loss.
