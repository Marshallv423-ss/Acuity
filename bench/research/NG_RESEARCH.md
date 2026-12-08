# Next-generation architecture research (NG cycle, from 2026-12-02)

Brief: investigate fundamentally different sharpening architectures beyond P15 (multiscale band-pass, directional, regularized deconvolution, continuous local estimation, learned analytical models). P15 (`5f78aa30…`) is frozen as `bench/baselines/AcuityP15.fx` (mirror `bench/baselines/candidate_ref_p15.py`, `3988e339…`). All experimental code is offline torch (`bench/ng_proto.py`, `bench/ng_sets.py`, `bench/_ng_*.py`); the production shader is not modified during the research. The only mirror change is a research toggle (`candidate_ref.BAND_HP`, default `None` = shipping output).

## Data discipline for this cycle

| Role | Data | Used for |
|---|---|---|
| Train / diagnose | CGVQD dev (XeSS input scale ×12, NPPD spp ×4, ALSARR ×4), FH6 dev (Clips 01–03), splat dev (Clothes), BSDS val (synthetic) | spectra, kernel fitting, LPIPS training, ablations |
| Select | CGVQD val (XeSS synthetic Park/Street, 6 clips) | choosing among candidates |
| Held-out (run once for this cycle) | CGVQD test (XeSS Bridge, spp Jungle, NVIDIA FRUC), FH6 test (Clips 05, 06, 08), DLSS test (Dawnwalker DLSS Balanced vs DLAA, 6 scenes), fresh (remaining ALSARR/NPPD levels, Gaussian splats), indep (Kodak/Urban100 synthetic) | final decision |

The held-out sets were each run once for earlier frozen versions (P11–P13) but never used to fit, tune or select any NG candidate. They are independent of NG development but are **not fresh**. No new data was downloaded (downloads need the owner's approval).

The unit of analysis is the clip (CGVQD/FH6) or scene (DLSS). Comparisons interpolate each method's Strength curve at a target intensity per clip and report the paired mean difference vs P15 with a 95% clip-bootstrap interval (`_ng_matched.py`). Intensity is matched two ways: mid-band gain g_mid (0.10–0.30 c/px) and gradient-energy gain g_grad.

## Findings on dev data

**NG-1, restoration spectra** (`_ng_spectra.py`, `claude_ng_spectra.json`). For aligned input/reference pairs, per radial frequency: the reference/input amplitude ratio ("ideal" gain), the MSE-optimal linear (Wiener) response, and the coherence (how much reference energy is linearly predictable from the input).
- Real renders (XeSS, NPPD, ALSARR, FH6 FSR 4.1.1, splats): the reference has more energy than the input in a band peaking at about 0.25–0.35 c/px (mean ideal − 1 ≈ +0.27). Near Nyquist the excess is much smaller (+0.06), and splats have less reference energy there than input.
- Coherence falls from 0.83 at 0.12 c/px to 0.48 at 0.26, 0.23 at 0.35 and 0.07 at 0.49. **The Wiener response is ≤ 1 at every frequency on every real-render family**: no linear filter reduces MSE against the reference. Fine reference detail is not phase-aligned with the input, so it cannot be restored by deconvolution; sharpening on real renders restores *energy* (perceptual contrast), not the reference's exact detail.
- Only the synthetic BSDS blur, TAA, upscale and noise sets have Wiener > 1 (they are linear degradations of the reference).

**NG-E1, least-squares restoration kernels** (`_ng_lsfit.py`, `claude_ng_lsfit.json`). Global 7×7 D4 and 72 kernels hashed by orientation × coherence × gradient strength, fitted on the real-render training data. Every bucket's MSE-optimal kernel blurs or is neutral: on strong coherent edges the mid-band response is +0.002 (zero), and elsewhere −0.06 to −0.97. **Direction C (regularized deconvolution) is information-limited on real game output.** A deconvolution that reduces reference error only exists for synthetic linear blur.

**NG-2, kernel responses** (`_ng_kernels.py`, `claude_ng_kernels.json`). P15's band high-pass (separable 5×5 q = 0.2) peaks at 0.34 c/px. It stays at 0.92 of peak at Nyquist and is anisotropic there: axis 0.40, diagonal 0.82, so it boosts checkerboard content most. It also keeps 0.34 of peak at 0.12 c/px. Its shape is close to a DoG 0.5/1.0. Least-squares 5×5/7×7 fits to the real-render energy target give a true band-pass: peak 0.29–0.31, Nyquist 0.29–0.37 of peak, more isotropic.

**H26, multiscale band-pass in P15's band slot** (sets `a1`, `claude_ng_a1_*.json`). Candidates: target-fitted 5×5/7×7, "reliable" (energy × coherence) 5×5, DoG 0.6/1.2, DoG 0.7/1.4. The results are a workload trade-off. At matched g_mid 1.2–1.3 the band-pass kernels:
- help XeSS dev (up to −4.9×10⁻³ LPIPS at g 1.3), FH6 dev (−1 to −10×10⁻³) and sharp BSDS, with 10–15% lower high-band gain,
- lose on NPPD (+0.7 to +4.4×10⁻³) and the synthetic soft families (BSDS blur/TAA/upscale/noise +0.3 to +9×10⁻³).

At matched g_grad the gains shrink (XeSS ≈ 0, FH6 −0.6 to −1.3). The 7×7 energy fit (least low-frequency gain) behaves oppositely to the others. **Classified Equivalent** (trade-off, not superior).

**H27, directional restoration** (sets `b1`, `b2`). Structure-tensor (Sobel, Gaussian ρ) orientation. P15's 1-D band profile is sampled bilinearly along the edge normal and blended with P15's isotropic band by coherence^p; P15 is the matched isotropic control. A straight step gets exactly the isotropic response (checked).
- Normal-only, p = 1: FH6 dev −3 to −8×10⁻³ LPIPS on all three clips (2–6%), ALSARR −4.7, sharp BSDS −1 to −4.
- XeSS dev +1.1 to +1.5×10⁻³ (CI excludes 0 over 12 clips) and NPPD +0.8.
- Tangent smoothing removes the gains. Ablations (p 0–2, ρ 0.7–2, wider profile) do not remove the XeSS loss.
- It costs about 4 bilinear fetches plus tensor maths in HQ.

**Classified Specialized** (FSR-like content), not general.

**NG-E2, perceptually trained band kernel** (`_ng_learn.py`). The band high-pass inside P15's full machinery (gate, noise support, Nyquist protection, range limiter) is a D4-symmetric DC-free kernel trained with Adam to minimise LPIPS at fixed g_mid (penalty), on random crops of CGVQD dev + FH6 dev.
- Two seeds converge to the same weights.
- The 5×5 version (**e2r2**) uses exactly the 24 taps P15's band term already reads.
- **NG1** = e2r2 × 1.16 (`claude_ng_candidate_ng1.json`), so that Strength maps to about P15's intensity.
- NG1's response: peak 0.26 c/px, axis Nyquist ≈ 0.06, diagonal Nyquist 0.50, more axis-weighted at 0.3 c/px (anisotropy 1.43).

Results (sets `e2`, `e3`, `fast`; matched g_mid 1.2 / 1.3, P15 baseline):

| Family | LPIPS Δ (×10⁻³) | Notes |
|---|---|---|
| **CGVQD val** (selection, unseen) | −4.7 / −8.1 (g_grad 1.2: −2.9), CI < 0 | detail −0.7/−1.2, PSNR +0.11 dB, g_hf −4%, oor −3% |
| FH6 dev (train) | −1.7 to −7.2 | all 3 clips |
| XeSS dev (train) | −0.8 / −2.1 (g_grad ≈ 0) | |
| ALSARR dev | −8.0 | |
| NPPD dev | +1.3 / +1.9 (CI > 0) | worse |
| BSDS synthetic | sharp −0.8/−8.7; blur +1.0/+1.6; **TAA +3.7/+5.8 (+11%)**; upscale +0.1/+0.7; noise +2.5/+3.9 | worse on soft synthetic |
| Splat dev | ≈ 0 | band term inactive there |
| Fast tier, val | −4.0 / −8.2 | same pattern as HQ |

Artefact checks on dev (`_ng_checks.py`, at matched intensity):
- flat-noise gain lower: 1.010 vs 1.020 at S0.8, 1.045 vs 1.073 at S2.4,
- HUD change about 8% lower (synthetic HUD over dev renders),
- FH6 temporal shimmer proxy tg_hf about 8% lower, and correction flicker lower,
- edge width, overshoot, ringing and halo probes identical.

## Pre-registered acceptance criteria for the held-out run (written before running it)

Candidate **NG1** (HQ and Fast), with P15 as baseline. Secondary, for information: B1n (directional, HQ). Targets: g_mid ∈ {1.15, 1.25} and g_grad ∈ {1.15, 1.25}.

**Superior** (eligible for promotion) only if all of the following hold:
1. Real-render held-out families (CGVQD test families, each FH6 test clip, DLSS test, fresh ALSARR/NPPD):
   - mean relative LPIPS change ≤ −1.0% at both g_mid targets and ≤ −0.5% at both g_grad targets,
   - no single family worse than +1.5% relative at any target.
2. On real renders at matched g_mid: mean detail RMSE not worse than +0.1, g_hf not more than 2% above P15, oor not more than 5% above P15.
3. Synthetic held-out (indep Kodak/Urban100): mean relative LPIPS regression across families ≤ 3%, and no family worse than +12%. Synthetic degradations are secondary to real game output (brief §11).
4. GPU cost: HQ and Fast default within +3% of P15 at 4K and 1080p (interleaved timing). Bit-exact behaviour everywhere the band term is inactive.
5. The dev artefact checks above (noise gain, HUD, temporal) are not worse than P15 at matched intensity.

Outcomes:
- 1 fails on a single family only: **Specialized**.
- Mixed results: **Equivalent** or **Inconclusive**.
- Because the held-out sets are not fresh, a pass is recorded as "Superior, provisional on fresh data", and the owner decides on promotion.

## Held-out result (run once, 2026-12-02; `claude_ng_final_*.json`, verdict `_ng_verdict.py` → `claude_ng_verdict.json`)

Relative LPIPS change vs P15 at matched intensity (negative = better). Families: CGVQD test (XeSS Bridge, spp Jungle, NVIDIA FRUC), FH6 test clips 05/06/08, DLSS test (6 scenes as one family), fresh NPPD/ALSARR. Fresh splats are excluded because the band term is inactive there (identical output).

| Candidate | g_mid 1.15 | g_mid 1.25 | g_grad 1.15 | g_grad 1.25 | Worst real family | Synthetic (indep) worst |
|---|---|---|---|---|---|---|
| **NG1 HQ** | −2.7% | −6.6% | −0.4% | −0.6% | DLSS +2.2% (g_grad 1.25), ALSARR +1.9% (g_grad 1.15) | TAA8 +16–17% |
| NG1 Fast | −2.7% | −8.4% | −0.6% | −0.8% | NVFRUC/NPPD +1.0 to +1.9% (g_grad) | TAA8 +17% |
| B1n HQ (directional) | −1.1% | −3.2% | −0.4% | −1.4% | ALSARR +1.9%, NPPD +1.1% (g_grad 1.15) | +2.3% |

Per-family detail for NG1 HQ (g_mid 1.15 / 1.25 / g_grad 1.15 / 1.25):
- XeSS −4.0 / −8.1 / 0.0 / −0.1%
- spp −8.3 / −21.7 / −5.0 / −2.3%
- FRUC −3.5 / −4.2 / +0.5 / +1.1%
- FH6 clips −0.4 to −2.7 / −1.3 to −2.2% (both matchings)
- DLSS −2.0 / −4.5 / **+1.1 / +2.2%**
- NPPD +1.2 / – / +1.0 / +0.3%
- ALSARR −5.8 / – / +1.9%

At matched g_mid, detail RMSE improves by −0.57/−1.09, g_hf by −5/−7% and oor by −2/−3.5%.

**Decision against the pre-registered criteria:**
- **NG1 fails criterion 1.** The g_grad means of −0.4/−0.6% miss the −0.5% bound at 1.15. DLSS reaches +2.2% and ALSARR +1.9%, both over the +1.5% per-family bound.
- **NG1 fails criterion 3** (synthetic TAA8 +16–17%).
- NG1's large mid-band-matched gains mostly vanish at matched gradient energy. It moves sharpening energy from near-Nyquist to the 0.15–0.3 c/px band, so at equal mid-band gain it simply sharpens high frequencies less. This is the "better because it sharpens less in one band" case the brief excludes.
- **Classification: Equivalent (frequency-balance trade-off), not promoted.** Its robust part is FH6 FSR and path-traced spp, which improve under both matchings.
- **B1n (directional) fails criterion 1 narrowly** (g_grad 1.15 mean −0.43%, ALSARR +1.9%, n = 2 clips). It passes criteria 2 and 3. Its FH6 gains hold under both matchings (−1.5 to −3.8% on every test clip), and DLSS changes by −0.8 to +0.8%.
- **Classification: Specialized / promising (FSR-type temporal upscaler output).** It needs about 4 extra bilinear fetches plus structure-tensor maths in HQ. Not promoted. It would need a fresh FSR/DLSS capture set to confirm.

**P15 remains the best validated production implementation.** No candidate showed independently validated, intensity-robust superiority.

**Competitors on the same held-out data** (`claude_ng_competitors.json`, `_ng_competitors.py`). P15's LPIPS, interpolated at each competitor setting's own g_mid, is lower at 165 of 227 competitor points.
- P15 wins on all real-render families except:
  - splats (W15),
  - low-intensity USM on XeSS/FRUC (W4),
  - some CAS/RCAS points on NPPD.
- The synthetic TAA and alias families favour CAS, RCAS, NIS and LumaSharpen (W3, W5).
- NG1 wins 172/233 and B1n 170/228.

## Implementation and cost of NG1 (experimental, not shipped)

`bench/experimental/AcuityNG1.fx` = P15 with the HQ/Fast band high-pass replaced by NG1. The knight weight is derived from an 8-bit-exact bilinear offset U = 233/256, which changes it by 0.9%. It uses the same fetch count: the pixel-shader path moves its 4 quadrant fetches to (±1.91, ±1.91), and the compute path regroups the 24 shared-memory taps. Lite is unchanged.
- Compile matrix: 3924 compiles, 0 errors/diagnostics (`claude_ng1_compile.json`).
- D3DCompile: 1308 entries, 0 warnings.
- GPU timing (`claude_timing_ng1.json`, `_ng1_timing.log`, RTX 5070, interleaved, normal mode, ms): NG1 vs P15 at 4K is HQ 0.2807 vs 0.2793 (+0.5%), Fast 0.2407 vs 0.2407, and HQ fixed 0.1969 vs 0.1968. Every 4K/1440p/1080p cell is within −1.1 to +2.3%. Lite (identical code) shows +2.3% at 4K, so that is the noise floor: there is no measurable cost difference.
- RGA (RDNA3, gfx1100, performance mode; `claude_rti_p15.json`, `claude_rti_ng1.json`), `AcuityPS` COST / VMEM / VGPRs, P15 → NG1:
  - HQ A1: 397/26/69 → 401/26/80.
  - Fast A1: 338/18/54 → 342/18/52.
  - HQ PQ: 624/26/69 → 628/26/80.
  - Compute path: CS 251/3/47 → 251/3/49.
  - HQ A0, Lite and the statistics passes are identical.
  - The +11 VGPRs on HQ do not show up in the RTX 5070 timing.
- Not run: SweetOpt on NG1, and GPU parity of AcuityNG1.fx vs the mirror. Because NG1 was rejected on the held-out verdict, its implementation was not validated beyond compile, timing and ISA.
- Timing reproduction of shipping P15 in the same run (4K): HQ 0.279 (reference 0.277), Fast 0.241 (0.235), Lite 0.172 (0.168), Lite fixed 0.0565 (0.058). That is within run-to-run drift of the reference table, and README is unchanged.
