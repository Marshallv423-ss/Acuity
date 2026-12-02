# Changelog

Shader versions are identified by the SHA-256 of `Acuity.fx` (see [STATUS.md](bench/research/STATUS.md)). Results are in the [research log](bench/research/README.md).

## Unreleased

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
