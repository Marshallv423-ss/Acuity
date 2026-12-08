# Changelog

Shader versions are identified by the SHA-256 of `Acuity.fx` (see [STATUS.md](bench/research/STATUS.md)). Results are in the [research log](bench/research/README.md).

## Unreleased

- **Repository audit (`tools/repo_audit.py`):** the pre-commit check failed with `WinError 206` ("filename or extension is too long") on large commits, because it passed every staged path on one git command line (Windows' limit is 32,767 characters; 1248 paths needed ~53,000). It now reads the index once and filters internally, sends object ids on stdin, reads scanned blobs through one `git cat-file --batch`, handles NUL-separated, Unicode and long paths, skips submodule entries, and writes UTF-8. Same checks and limits; full-report output unchanged. New regression tests: `tools/test_repo_audit.py`.
- **P19 — `d63eb0ce…` (limitations review of P18; three corrections):** 13 suspected limitations were tested as hypotheses with synthetic temporal events, real frames, ablations, a reprojection oracle and native timing ([P19_RESEARCH.md](bench/research/P19_RESEARCH.md)); only three confirmed defects were changed.
  - **scRGB (HDR, `BUFFER_COLOR_SPACE=2`), every tier and path:** the sharpening change is now a luminance gain (at most 2×, the rest added equally) instead of the same amount added to R, G and B. The old way pushed dark channels of saturated colours below zero and visibly shifted their hue (0.24–0.35% of pixels on real frames). Colours now keep their chromaticity; brightness and detail results are unchanged. scRGB output therefore differs from P16–P18; SDR, HDR10 and HLG are unaffected.
  - **SDR chroma term (HQ):** now respects Grain protection and the regional noise floor, like the luma correction. With Grain protection 0.5, colour noise on soft content is no longer amplified (gain 1.13 → 1.01); at the default setting the output is within 0.004 of an 8-bit code of P18.
  - **Temporal mode (`ACUITY_TEMPORAL=1`), HQ:** the history check also compares the diagonal neighbours and the pixels 3 px away, which the sharpening reads. Before, a moving particle, glint or thin line next to a pixel could leave the previous frame's sharpening in place for a few frames (up to about 6 codes). Still scenes are stabilised slightly less (amplification −19.3% instead of −20.6% vs no history at strong settings) with slightly better image quality; moving scenes are unchanged.
  - Tested and left unchanged (no meaningful effect, or a worse trade-off): rejection on orientation, coherence, shock curvature and confidence changes, temporal colour flicker, fp16 precision, chroma luma leakage, shock-side flicker, combined term bounds, intermediate storage. Documented limits: no motion-compensated history (even perfect engine motion vectors would cut moving-scene flicker by only 8–12%), weak crossing textures at Strength > 1.2 (WEAKNESSES W24, W25).
  - Competitor temporal benchmark (owner request): on a still camera Acuity's normal path adds more TAAU shimmer than LumaSharpen and AdaptiveSharpen at the same sharpening level (while restoring detail 5–10% better); the temporal mode brings it to AdaptiveSharpen's level (WEAKNESSES W27).
  - Cost (RTX 5070): pixel and compute paths within 1% of P18 in normal mode; the temporal path +7–9% (0.19 / 0.36 / 0.84 ms at 1080p / 1440p / 4K), no extra cost in Performance Mode; Performance Mode 4K pixel path +1.6–4.2% over four runs (the colour term's grain support). P18 is kept in `bench/baselines/AcuityP18.fx`.
- **P18 — `a56e2308…` (P17's restoration on the compute and temporal paths):** with `ACUITY_COMPUTE=1` or `ACUITY_TEMPORAL=1`, HQ with regional adaptation now runs all of P17's edge-directed terms (tangent band, shock step, tangent detail, SDR chroma); before, these paths fell back to P16's HQ. The normal pixel path is unchanged (identical to P17).
  - The compute path gives the pixel path's output (max 0.06 of an 8-bit code, the same as P16's own compute-vs-pixel difference). The history stabilises the full correction; the chroma term stays spatial.
  - The temporal match also checks luma 2 px away, because the new terms read that far: on synthetic disocclusions the correction trail is 30–50% lower than P17's temporal mode (and a version without this check was 15–45% higher).
  - Temporal on 15 QRISP TAAU segments at matched intensity: frame-to-frame error amplification 3–5% below P17 spatial and within +0.3% / −2.4% of P17 temporal, LPIPS within 0.4% of P17 spatial and 0.2–0.3% better than P17 temporal, DISTS better than both.
  - Cost (RTX 5070): HQ compute about the same as P17's pixel path; HQ temporal 0.18 / 0.33 / 0.80 ms at 1080p / 1440p / 4K (P17 temporal 0.10 / 0.17 / 0.46, without the new terms). Previous-frame history is read once per tile through shared memory (bit-exact, 4–6% faster temporal).
  - `ACUITY_TANGENT=0` still gives P16 exactly, now on every path. Record: [P18_RESEARCH.md](bench/research/P18_RESEARCH.md); P17 is kept in `bench/baselines/AcuityP17.fx`.
- **Competitor benchmark of P17** (owner request, pre-registered): at matched intensity on the 12 v2 sets, P17 has lower LPIPS than LumaSharpen (+4 to +10% for LumaSharpen) and AdaptiveSharpen (+6 to +9%), with DISTS mixed at some operating points (`claude_cmp_summary.json`); CAS reaches the matched intensities on at most 4 of 12 sets. The competitor temporal line is not yet run.
- **Tooling:** `_rti_baseline.py` no longer caches per-entry RGA failures (they had made 8 transient Lite HDR failures permanent); harness `gpu/gpurun_p18.exe` runs the pre-pass on the compute path.

- **P17 — SHA in STATUS.md (HQ quality; other tiers bit-exact with P16):** HQ with regional adaptation (the default) gains four edge-directed terms, computed from one new full-resolution pre-pass:
  - the mid-band boost is averaged along the local edge direction, capped at 1.25× the pixel's own term;
  - one explicit shock-filter step pulls coherent edges toward the local 3×3 maximum or minimum, so edges get steeper without overshoot;
  - at Strength above 1.2, the pixel-scale detail is also averaged along edges, except in very soft regions;
  - SDR only: a small colour-difference sharpening term in soft-reading regions.

  New definition `ACUITY_TANGENT` (default `1`); `0` restores P16's HQ output exactly, at P16's cost. Fast, Lite, `ACUITY_ADAPTIVE=0` and the compute/temporal path are bit-exact with P16.
  - **Measured at matched sharpening intensity** (12 image sets: game upscaler output, renders, photos):
    - pooled LPIPS −0.9% and DISTS −1.8% at the default intensity; −1.7% and −4.0% at strong presets;
    - no increase in overshoot, high-band gain or temporal error;
    - ColorVideoVDP higher on all 20 moving TAAU test segments.
  - **The gain is small:** side by side at 2× zoom, P17 and P16 stills are not visibly different. The components were selected on development data, and a pre-registered fresh-data check transferred only part of the default-point gain.
  - **Cost:** HQ default is about 2–2.4× P16's (RTX 5070: +0.08 ms at 1080p, +0.42 ms at 4K).

  Record: [P17_RESEARCH.md](bench/research/P17_RESEARCH.md), "P17 decision". P16 is kept in `bench/baselines/AcuityP16.fx`.
- **Research only (shader unchanged, P16 retained):** a sharpening-quality cycle (P17) tested where and how far to sharpen: local allocation, limiter range and allowance, and directional (edge-tangent) refinement of the mid-band boost. The frozen candidate improved LPIPS at matched intensity on most real-render test families. It also had lower temporal shimmer and noise gain, with edges unchanged. However, it exceeded the pre-registered overshoot limit at higher intensity and raised the worst-pixel change on HUD elements, so it is not promoted. Follow-up variants, selected on development data only: a cap on the smoothed term (fixes the HUD peak), edge-tangent smoothing of the pixel-scale detail as well, and a cheaper local tensor with one fewer full-resolution pass. Together (P17f) they improve LPIPS by about 2–4% on development real renders with no measured artefact regression. They cost +2–5% on synthetic linear blur. HQ cost at 4K is about 2.1× P16's in the packed build (P17g). A pre-registered check on one never-used real-render set (Gaussian-splat Dock) was consistent. On the regression suites, P17f passed the pre-registered real-render, overshoot and synthetic criteria: about −2.8% / −5.3% LPIPS at matched intensity. It missed one artefact check, the worst-pixel HUD change (+3–6%), so it is rated Equivalent / Inconclusive and P16 is retained. A pre-registered check on fresh, never-used data (SRGD Unreal Engine renders, 540p upscaled 2× bicubic vs native 1080p) did not support P17f: about +2.3% / +0.9% LPIPS vs P16 at matched intensity, worse in 3 of 4 scenes. Its gains so far hold on temporal-upscaler output only. The loss comes entirely from smoothing the pixel-scale detail term in very soft regions. A variant that fades that smoothing out by regional softness (P17h, experimental define `ACUITY_TANGENT_DETAIL_FADE`) gives the same output as P17f on temporal-upscaler content and is neutral on the SRGD development scenes (+0.2%). It costs no more than P17g. A pre-registered held-out check on four unseen SRGD scenes confirmed it: P17h is within ±0.2% of P16 there, while P17f is about 2.5% worse. P17h is now the candidate. Fresh DLSS/FSR/XeSS captures are still required for any promotion (requirements: `bench/research/CAPTURE_GUIDE.md`). The HUD worst-pixel increase was analysed: it is isolated on glyph curves, and the HUD as a whole changes less than with P16 at the same scene intensity. A shared-memory compute version of P17h's pre-pass (`ACUITY_TANGENT_CS`, same output) cuts HQ cost at 4K from about 2.1× to 2.0× P16's. A pre-registered check on fresh output from a current neural temporal upscaler (Arm NSS on Arm's Bistro scene) did not support P17h either: about 4–6% better LPIPS than P16 at higher intensity, but slightly worse (+0.4–0.8%) at moderate intensity, where both sharpeners look best; detail error was lower throughout. P16 stays. A third pre-registered check, on Qualcomm's QRISP test scenes (DLSS 2.2 and FSR 1.2 output against a supersampled reference), did not support it either: on average equal to P16, worse on every DLSS scene (up to about 3%) and slightly better on FSR. The P17 line was closed without promotion at that point; it was reopened under a holistic evaluation framework and shipped as P17 (above). Test orchestration: RGA results are cached by generated compiler output, and the compile, warning and RGA checks run in parallel. Record: [P17_RESEARCH.md](bench/research/P17_RESEARCH.md); experimental shader `bench/experimental/AcuityP17c.fx` (not for general use).
- **P16 — `210713ee…` (performance only, output bit-exact):** the compute and temporal history paths (`ACUITY_COMPUTE` / `ACUITY_TEMPORAL`) are 1–4% faster on the RTX 5070, recovering the small slowdown introduced in P12/P14 (W19). The pixel-shader paths are unchanged.
- **Research only (shader unchanged, P15 retained):** a next-generation architecture cycle covering multiscale band-pass kernels, directional (structure-tensor) restoration, regularized deconvolution, least-squares and LPIPS-trained kernels. Each was validated once against held-out data with acceptance criteria fixed beforehand. No candidate was robustly better at matched intensity, so none ships. The record is in [NG_RESEARCH.md](bench/research/NG_RESEARCH.md), and an experimental shader is in `bench/experimental/AcuityNG1.fx` (not for general use). Also corrected: the compute and temporal paths are 1–4% slower than P11 at 4K, not unchanged as stated for P12/P15 below (W19). The default pixel-shader path is faster.
- **P15 — `5f78aa30…`:** three new debug views: "Regional softness gate" (white = pixel-scale restoration, black = mid-band boost), "Regional noise floor" (the grain threshold; white = 8 codes) and "Limiter attenuation" (white where the local range limit removes the correction). All other output is bit-exact with P12, and timing is unchanged. New opt-in `ACUITY_LITE_FAST_BAND=1` (Lite only): about 15% faster Lite default (4K 0.168 → 0.141 ms) with a 4-fetch mid-band kernel, slightly less accurate on sharp content; the default is unchanged and bit-exact.
- **P12 — `4ae69791…` (performance only, output unchanged on SDR and HDR10/HLG):** removed redundant clamps on back-buffer reads (UNORM back buffers are already in [0, 1]) and moved the debug view behind a branch. The output is bit-exact against P11 on real game frames in every tier and mode. RTX 5070 at 4K: HQ 0.307 → 0.281 ms, Fast 0.258 → 0.236 ms, HQ fixed 0.207 → 0.195 ms; Lite default is unchanged at 0.175 ms. Found with the ReShade Testing Initiative tools (fxstat + AMD RGA). The measurement tooling is in `bench/build_rti.bat`, `bench/_rti_baseline.py`, `bench/_equiv_gpu.py`, `bench/_time_variants.py` and `bench/_time_breakdown.py`, documented in `bench/research/TOOLS.md`.
- **Validation of P11 (shader unchanged):** new real-game benchmarks: Forza Horizon 6 FSR 4.1.1 vs native TAA (`bench/fh6_data.py`) and The Blood of Dawnwalker DLSS Balanced vs DLAA at 1440p (`bench/dlss_data.py`). At matched intensity, P11 HQ has the lowest LPIPS of all sharpeners tested on both (FH6 0.1451, below the unsharpened input's 0.1457; DLSS 0.0696, USM 0.0734). It was verified in-game (1440p, a mirror of the shader reproduces the game output), with no foliage shimmer in motion.
- **Rejected (measured, not shipped):** H21 (pooled range limiter), H22 (moving the softness switch later or removing it) and H23 (Gaussian band kernel). The softness switch is now a documented trade-off: see W3 and W15 in WEAKNESSES.md. W4 (USM's lower detail RMSE) is recorded as a limit.

## P11 — `5d5b799b…` (2026-12-01)

- **Changed:** Lite (`ACUITY_FAST=2`) now has the mid-band boost. With `ACUITY_ADAPTIVE` 1 or 2 it runs the same three statistics passes as HQ and Fast, and where a region reads as sharp it blends its 5-texel term toward 4 × Strength × (1 − protection × Nyquist cue) × (luma − 5×5 blur), with grain support at 3× the regional noise floor, under its existing range limit. Soft regions behave exactly as before. HQ, Fast and `ACUITY_ADAPTIVE=0` are unchanged.
- **Measured** (real-render test clips, matched intensity): Lite at default is sharper and more accurate than P10 Lite on XeSS (LPIPS 0.0365 vs 0.0371, detail 12.62 vs 13.18, at g 1.118 vs 1.088), frame generation and path-traced frames (LPIPS 0.156 vs 0.169, the lowest of all sharpeners tested). Flat-noise gain at default is 1.008 (was 1.043). Slightly worse on synthetic TAA blur and upscaling (Kodak/Urban100 TAA8 LPIPS 0.0391 vs 0.0329), as for HQ.
- **Cost:** Lite default at 4K 0.098 → 0.170 ms (1080p 0.030 → 0.046 ms). Lite fixed strength (`ACUITY_ADAPTIVE=0`) stays at 0.064 ms.
- Also: GPU motion check of P10 (no regression vs P8), and harness updates for the Lite statistics passes.

## P10 — `0c0ae012…` (2026-12-01)

- **Changed:** the mid-band boost now shares the pixel-scale term's fine-pattern protection: gain 4 × Strength × (1 − Fine-pattern protection × Nyquist cue), was 1.875 × Strength. The Fine-pattern protection slider now acts in every region. In P9 it had no effect where the band term was active.
- **Measured** (matched intensity): better than P9 on real XeSS, path-traced and frame-generation test clips (e.g. XeSS LPIPS 0.0394 vs 0.0406, detail 12.72 vs 13.17) and on already-sharp photos. Flat-noise gain at default is 1.020 (P9 1.033). Slightly worse than P9 on synthetic TAA blur (LPIPS 0.0318 vs 0.0286 on Kodak/Urban100).
- **Cost:** unchanged from P9 (4K HQ 0.293 ms).
- Also in this release: the repository maintenance below, and the rejected hypotheses H16 (looser limiter) and H18 (partial pixel term).

### Repository and documentation

- Added `AGENTS.md`, this changelog, `THIRD_PARTY_NOTICES.md`, `tools/repo_audit.py` and version-controlled Git hooks (`.githooks/`). The CLAUDE.md and AGENTS.md instructions now include the repository-maintenance policy and Git authorization boundaries.
- Added an independent Kodak/Urban100 matched-intensity check of P9 (`bench/research/claude_p9_indep.json`). It shows regressions vs P8 on synthetic TAA blur and upscaling, recorded in the new weakness register (`bench/research/WEAKNESSES.md`).
- Rejected H18 (partial pixel-scale term in sharp regions): it helps synthetic TAA and hurts real XeSS.

## P9 — `532d6059…` (2026-12-01)

- **New:** in HQ and Fast with `ACUITY_ADAPTIVE` 1 or 2, regions that read as already sharp (typical DLSS/XeSS/TAA output) use a mid-band boost: luma minus a 5×5 blur, gain 1.875 × Strength, grain support at 3× the regional noise floor, under the existing local-range limiter. Soft regions behave exactly as P8.
- **Effect (measured offline):** on real XeSS/frame-generation test clips, the default Strength 0.8 reaches about the mid-band sharpening intensity that P8 needed Strength 2.4 for. P8 could not reach it at all on noisy path-traced frames. Not yet verified in-game.
- **Measured** (real-render test, run once; matched mid-band intensity): much lower error than P8 on XeSS, NVIDIA frame generation and path-traced clips. Better than CAS, RCAS, NIS, LumaSharpen, AdaptiveSharpen and the original Acuity. Plain USM σ1 is slightly better on LPIPS on XeSS and frame generation, with more overshoot.
- **Cost (4K, RTX 5070, D3D11):** HQ default 0.257 → 0.294 ms, Fast 0.211 → 0.254 ms. Lite and fixed mode are unchanged.
- **Known trade-offs:** already-sharp photos are now visibly sharpened (by design). Synthetic upscale LPIPS is slightly worse. Lite and `ACUITY_ADAPTIVE=0` are unchanged.

## P8 — `01d913a4…`

- HQ/Fast soft-peak allowance gated by regional softness (saturate(2m − 1)), so thin lines and dots that are already sharp are not overshot. Mode 1 HQ/Fast now runs three statistics passes.

## P7 — `6d902f8d…`

- SDR colour: the correction is a pure luma shift clamped to the RGB cube (R−Y and B−Y preserved exactly) in every tier. Gather-based cell pass.

## P6 — `d2a4b7ea…`

- `ACUITY_ADAPTIVE=1` (default): regional noise floor only, with Strength applied as set. Regional strength scaling moved to mode 2.

## P5 — `86c3f70d…`

- Regional statistics passes (Blocks, Cells, Scale): softness-scaled strength and a regional noise floor. Now `ACUITY_ADAPTIVE=2`.

## Earlier

- Claude phase 2: peak gate, green slope cue, compute temporal path, Lite tier.
- Codex: BSDS protocol, slope-overlap estimator, HQ and Fast tiers, frozen candidate `84e78d86…` ([RESULTS.md](bench/research/RESULTS.md)).
- Original Acuity: 9-tap sharpener with temporal history ([archived](bench/reference/AcuityOriginal.fx)).
