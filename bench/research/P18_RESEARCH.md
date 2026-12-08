# P18: P17's edge-directed terms on the compute and temporal paths

Goal (owner, 2026-12-07): P17's restoration (structure tensor frame, tangent band, shock step, tangent detail, SDR chroma) must also run with `ACUITY_COMPUTE=1` and `ACUITY_TEMPORAL=1`. In P17 these paths fall back to P16's HQ, because `_ACUITY_TANGENT` requires `!_ACUITY_CS`. The scope is integration, correctness, validation and performance, not new algorithms. Baselines: P16 `bench/baselines/AcuityP16.fx` (`210713ee…`), P17 `bench/baselines/AcuityP17.fx` (`622da3e9…`).

## Design (before any measurement)

- The P17 pre-pass (`AcuityGradientPS`, RGBA16F: band, detail, frame, shock flag) also runs before the compute pass. Its taps reach ±3 px bilinear along the tangent, beyond the compute tile's 2 px apron, so it stays a separate pass rather than shared memory.
- `AcuityCS` applies the same per-pixel terms as `AcuityAnalyze`, through shared helpers (`AcuityTangentDetailTerm`, `AcuityEdgeBand`). The corrected value enters the history, so the temporal blend, its luma-match rejection, radius clamp and range limits act on the full P17 correction.
- Chroma is added in `AcuityApplyPS` after the luma correction, as in the pixel path. It is spatial (not in history): history holds one luma correction per pixel.
- Fast, Lite and fixed strength are unchanged (P17 terms are HQ + regional only).

## Evaluation criteria (pre-registered 2026-12-07, before any P18 output was rendered)

1. **Pixel path unchanged:** P18 with `ACUITY_COMPUTE=0`, `ACUITY_TEMPORAL=0` matches P17 at 0 codes (`_equiv_gpu.py`); `ACUITY_TANGENT=0` matches P16 at 0 codes in every path.
2. **Compute spatial consistency:** P18 compute (no history) vs P18 pixel path: max and mean |difference| no larger than P16's own compute-vs-pixel difference plus the 16-bit storage of the correction (P16 baseline measured with the same frames and script).
3. **Temporal with history off:** `TemporalStability = 0` gives the compute-spatial output exactly.
4. **Temporal quality and stability** on the QRISP TAAU sequences used by the P17 temporal line (`_v2_temporal.py` segments; still and moving), series P16 spatial, P17 spatial, P17 temporal (= P16's temporal correction), P18 temporal, at matched g_mid:
   - frame-to-frame error amplification (still: unwarped; moving: engine-motion warped): P18 temporal ≤ P17 spatial, and not materially above P17 temporal (≤ +5%);
   - final-frame LPIPS/DISTS vs the reference: P18 temporal no worse than P17 spatial by more than 0.5% pooled, and better than P17 temporal;
   - video metrics (ColorVideoVDP JOD, CGVQM-5): P18 temporal ≥ P17 temporal on most segments.
5. **Ghosting and rejection:** synthetic sequences with a scene cut, a disocclusion (moving occluder) and a subpixel pan: the correction trail (|temporal − spatial| on the frames after the event) for P18 temporal no larger than P17 temporal's. Visual crops of the worst frames.
6. **Chroma:** colour-difference frame-to-frame amplification on still segments for P18 temporal not above P17 spatial's (chroma is spatial in both).
7. **Correctness:** zero Strength gives the input exactly; NaN/Inf inputs give finite output; borders and odd sizes; all colour spaces (chroma SDR only); compile matrix 0 errors; `warning_check` 0 warnings.
8. **Performance (RTX 5070, D3D11):** HQ compute and temporal timings at 1080p/1440p/4K, normal and Performance Mode, against P17 spatial and P17 temporal; RGA for the compute shader (VGPRs, scratch). Acceptable: P18 temporal costs no more than P17 spatial plus P17's temporal overhead over P16 spatial (≈ additive), at practical real-time levels.

Promotion: when 1–3 and 7 hold and 4–6 show preserved P17 spatial quality with functional temporal stabilization and no unacceptable regression, on the totality of evidence.

## Results (2026-12-07)

Shaders: `bench/experimental/AcuityP18.fx` (`f1fc13e4…`, history match on the 1 px cross as P16/P17; called P18a below), `bench/experimental/AcuityP18w.fx` (`208e51d0…`, adds the 2 px cross to the history match, research define `ACUITY_MATCH_REACH`), `bench/experimental/AcuityP18s.fx` (`da7c193d…`, P18w with the tile's previous history words in shared memory: one load per tile texel instead of 9 per pixel; bit-exact with P18w, 0.000 codes on all 12 ghost-test sequences at S0.8 and S2.4), production `Acuity.fx` = P18s without research comments (`a56e2308…`, frozen as `bench/baselines/AcuityP18.fx`; generated HLSL identical to P18s in 108 configurations, every tier × colour space × ADAPTIVE × path, ignoring `#line`; P18s and P18w generate the same output, so every P18w quality result below holds for production). Harness: `bench/gpu/gpurun_p18.exe` (gpurun built from the P18 source: pre-pass before the compute pass, `GPURUN_HISTORY_SLOT`, `GPURUN_LINEAR_INPUT_SLOT`; `gpurun.exe` untouched).

Harness pitfall found on the way: `native_baselines.compile_fx` is `lru_cache`d by source path and writes `research/native/<stem>_…hlsl`. A prefixed-define copy with the same file name (`ACUITY_TANGENT=0` test) overwrote the generated HLSL of the undefined shader, and later cache hits ran the variant. The first consistency run therefore showed a false 45–181-code compute-vs-pixel difference (`claude_p18_consistency_stale_cache.json`, kept as a record). `_p18_consistency.py` now gives variant copies their own stem.

1. **Pass.** Pixel path vs P17: 0.0000 codes (5 real frames × 7 controls). `ACUITY_TANGENT=0` vs P16: 0.0000 on the compute and temporal paths (pixel path inherited from P17, `claude_equiv_p17t0_vs_p16.json`). (`claude_p18prod_consistency.json`)
2. **Pass.** Compute vs pixel: max 0.030–0.062 codes, mean ≤ 0.0011; P16's own compute vs pixel on the same frames: max 0.031–0.062, mean ≤ 0.0012. One case is above P16 (S4.0: 0.0615 vs 0.0564), within the 16-bit storage of the correction.
3. **Pass.** Temporal with Stability 0 = compute: 0.0000 codes in all cases.
4. **Pass** (`_p18_temporal.py`, `_p18_summary.py` → `claude_p18_temporal_summary.json`; QRISP TAAU, 3 still + 12 moving segments: every 5th of the 60 moving `_th_eval` segments, all 12 scenes, to bound the run; history from frame 8 at 60 fps, metrics on frames 22–29; matched g_mid 1.10 / 1.15 / 1.25, pooled = segment-weighted over the 15):
   - amplification: P18 temporal −2.8 / −3.9 / −4.8% vs P17 spatial, +0.3 / +0.3 / −2.4% vs P17 temporal (limit +5%). Still segments −12 to −21% vs P17 spatial (stabilisation works); moving −0.5 to −0.8%.
   - LPIPS vs P17 spatial +0.35 / +0.39 / +0.35% (limit +0.5%), vs P17 temporal −0.22 / −0.31 / −0.34% (better). DISTS −0.11 / −0.35 / −0.68% vs P17 spatial and −0.65 / −1.01 / −3.71% vs P17 temporal.
   - P18a: amplification −3.1 / −4.2 / −5.2% vs P17 spatial; LPIPS +0.42 / +0.48 / +0.49% vs P17 spatial (just inside), −0.16 / −0.22 / −0.20% vs P17 temporal.
   - The LPIPS cost of temporal stabilisation sits on the still segments (+1.3 to +1.6% for P17 temporal, P18a and P18 alike); moving +0.10 to +0.21%.
   - Video metrics: see below.
5. **P18a fails, P18 passes** (`_p18_ghost.py`; FH6 and Dawnwalker frames; trail = |temporal − own compute spatial|; `claude_p18_ghost.json`, `claude_p18_ghost_w.json`, worst-frame crops `research/claude_p18_ghost/`):
   - scene cut (5 frames after): P17 T mean 0.001–0.003 codes, P18a the same, P18 0.000;
   - disocclusion (pixels uncovered within 4 frames): P17 T 0.075–0.114, **P18a 0.086–0.165 (+15 to +45%)**, P18 0.035–0.082 (−29 to −53%); p99 P17 T 1.10–1.84, P18a 1.21–2.24, P18 0.53–1.47;
   - subpixel pan: P17 T 0.247–0.440, P18a 0.236–0.431, P18 0.212–0.379.
   - Cause in P18a: its correction reads up to 4 px away (tangent taps ±3 px on the pre-pass) while the history match tests luma on the 1 px cross, so pixels whose own neighbourhood is unchanged but whose correction changed (an edge moved 2–4 px away) blend stale history. The trail is not proportional to the correction: on uncovered pixels P18a's correction is smaller than P17 T's (0.79 vs 0.88 codes, FH6 S0.8) but its trail larger (ratio 0.17 vs 0.12). P18 adds the 2 px cross (luma from the tile's existing taps, 4 extra history loads, temporal path only).
6. **Pass.** Colour-difference amplification, P18 temporal vs P17 spatial: −0.4 to −0.2% still, 0.0% moving. (P17 temporal has no chroma term: −3.6 to −7.2%.)
7. **Pass** (`_p18_correct.py` on P18a and on production, identical figures: `claude_p18_correct.json`, `claude_p18prod_correct.json`; sizes 131×97, 1×17, 17×1, 333×177 × colour spaces 1–4 × 5 controls): compute vs pixel at P16's level (SDR max 4.9e-4 for both; scRGB 3.6e-3 vs P16 3.9e-3); pixel path = P17 in every case; Strength 0 = input exactly (compute and temporal); NaN, ±Inf and 6e4 scRGB pixels: 0 non-finite output pixels (frame 0 and the 5 following history frames). Compiles 4116 / 0 errors (`claude_compile_p18prod.json`); D3DCompile 1372 / 0 warnings (`claude_warnings_p18prod.json`).
8. RGA (RDNA3 gfx1100, HQ ADAPTIVE 1, performance / normal mode; production `claude_rti_p18.json`, P18w `claude_rti_p18w.json`, both 72 configurations, 0 errors; P18a `claude_rti_p18_cachederr.json` (HQ rows valid; its 8 Lite scRGB/HDR failures were stale cache entries, see ENGINEERING.md); P17 `claude_rti_p17_nocache.json` 72 / 0 errors). Compute shader: P17 254 / 289 → P18 281 / 333, VGPRs 47 → 53 / 55, VMEM 3 → 6 / 9. Temporal: P17 313 / 357, P18a 339 / 400, P18w 355 / 416 (VMEM 17 / 20), **production 337 / 398, VGPRs 54 / 60, VMEM 9 / 12** (shared history tile); no scratch anywhere. Added passes: the shared pre-pass (`AcuityGradientPS`, cost 408, as in P17's pixel path) and the chroma term in `AcuityApplyPS` (14 → 197). Timing: see below.

**Video metrics (criterion 4, third line; `_p18_video.py` → `claude_p18_video_still.json`; frames 12–29, matched g_mid 1.15 / 1.25):** on the 3 still segments P18 temporal (P18w; production is code-identical) has ColorVideoVDP JOD and CGVQM-5 ≥ P17 temporal in 6 / 6 segment × target cases (JOD +0.0026 to +0.015; CGVQM +0.09 to +1.10). Against P17 spatial: JOD ≥ in 3 / 6 (the other 3 within −0.0024), CGVQM ≥ in 4 / 6. The moving-segment video line was not run in this cycle (GPU time went to the history fix and timing); the moving per-frame metrics above cover moving content.

**Timing (criterion 8; `_time_p18.py`, RTX 5070, D3D11, normal mode, interleaved median of 11; production `claude_timing_p18.json`, P18w `claude_timing_p18w.json`, P18s vs P18w `claude_timing_p18s.json`), ms, P16 / P17 / P18:**

| | pixel | compute | temporal | additive bound (P17 pixel + P17 temporal − P16 pixel) |
|---|---|---|---|---|
| 1080p | 0.072 / 0.153 / 0.153 | 0.079 / 0.079 / 0.160 | 0.097 / 0.097 / **0.177** | 0.178 |
| 1440p | 0.125 / 0.273 / 0.275 | 0.136 / 0.137 / 0.283 | 0.169 / 0.168 / **0.334** | 0.316 |
| 4K | 0.277 / 0.681 / 0.679 | 0.366 / 0.363 / 0.725 | 0.459 / 0.459 / **0.795** | 0.863 |

- P18 compute costs about the same as P17's pixel path (+0.007 ms at 1080p/1440p, +0.045 at 4K): the pre-pass dominates on every path.
- Temporal is within the additive bound at 1080p and 4K and 5.8% (0.018 ms) above it at 1440p. The shared history tile (P18s) made temporal 4–6% faster than P18w at no output change (P18w 0.831 / 0.354 / 0.184 ms at 4K / 1440p / 1080p); P18a (1 px match) was 0.817 / 0.340 / 0.179.
- Performance Mode was not timed in this cycle.

## P18 decision (2026-12-07)

Criteria 1–3, 5, 6, 7 pass; 4 passes (amplification and LPIPS/DISTS on 15 segments; video metrics on the 3 still segments); 8 passes at 1080p and 4K and misses the additive bound by 0.018 ms at 1440p, at 0.33 ms absolute. **Promoted on the totality of evidence: production `Acuity.fx` = P18 `a56e23087ce5ec388149dcebfc8f773458e0e14ad992d3713f1b678cfb2fdfd4`**, frozen as `bench/baselines/AcuityP18.fx`. P17's pixel path is unchanged (0 codes); `ACUITY_TANGENT=0` gives P16 on every path. Disclosed limits: moving-segment video metrics not run; Performance Mode not timed; 1440p temporal slightly above the additive cost bound; moving segments sub-sampled (12 of 60).
