# P17 sharpening-quality research (from 2026-12-02)

Brief: improve the sharpening algorithm itself beyond P16, with image quality first. P16 (`210713ee…`) is the frozen production baseline. Its quality is identical to P15 (`bench/baselines/AcuityP15.fx`, mirror `candidate_ref_p15.py`). Prototypes are offline torch (`bench/_p17_*.py`). Mirror changes are default-off research toggles only (`candidate_ref.LIMIT_R5`), so shipping output is unchanged.

## What the NG cycle already settled (do not repeat)

See [NG_RESEARCH.md](NG_RESEARCH.md).
- Real renders hit a linear information limit (W20): the Wiener response is ≤ 1 everywhere, and coherence is 0.48 at 0.26 c/px. Sharpening on game output restores *energy* (perceptual contrast), not the reference's exact detail.
- Global kernel shape: band-pass (H26) and LPIPS-trained (NG1) kernels win at matched mid-band gain but not at matched gradient energy. Their gain comes from moving energy between bands.
- Directional normal-only band (B1n) is robust on FSR (FH6) under both matchings but loses on XeSS dev, NPPD and ALSARR.

The open axes are therefore **where** to sharpen (spatial allocation and local estimation), **how far** (limiting), and directional refinement that is robust across families.

## Data discipline

| Role | Data |
|---|---|
| Train / diagnose | CGVQD dev, FH6 dev, splat dev, BSDS val |
| Select | CGVQD val |
| Regression suites (used by earlier cycles; not fresh) | CGVQD test, FH6 test, DLSS test, fresh ALSARR/NPPD, indep |
| Promotion evidence | **fresh captures only** (not yet available; needs the owner's captures or an approved download) |

No held-out set is run until a candidate is frozen and the criteria below are written.

## Experiments

Numbers are relative LPIPS change vs P16 at matched intensity (paired per clip, `_ng_matched.py` / `_p17_summ.py`) unless stated. "1.15/1.25" are g_mid or g_grad targets.

### Side item: SweetOpt on P16 (performance only)

All four configs completed (`bench/ext/sopt-out-p16/{hq,fast,lite,compute}/sopt-report.md`). Of 13 regions with variants, 12 were rejected:
- scRGB clamp/max removal relies on [0, 1] inputs, which is false for scRGB.
- PQ `saturate` removal relies on the same assumption, and that `saturate` is the guard against `pow` NaN.
- HLG/HDR rewrites are not bit-exact and show no gain on the target GPU.
- The Block-pass reassociation is not bit-exact and not faster.
- The settings clamp relies on the slider limits; presets can hold values outside them.

The one bit-exact, full-range rewrite (S368: regional texel `pix/64 + 9/1024`, one DXBC `add` fewer) passed a numpy sweep over pixels 0..2²¹ (0 differences) and GPU equivalence (`claude_equiv_s368*.json`, 51/51 cases at 0 codes). RTX 5070 timing (`claude_timing_s368.json`): default paths −0.0 to −1.2%, against fixed-mode controls drifting up to +3.4%. **Not measurably faster; parked** in `bench/experimental/AcuityS368.fx`.

### O1: oracle spatial allocation (`_p17_oracle.py`)

P16's own S0.8 correction is re-weighted per tile so that each tile's band energy matches the reference. This is an upper bound on what better local estimation could achieve. U = uniform scaling of the same correction (the control).
- Tile 32, g_grad 1.15/1.25:
  - FH6 dev: −2.5 to −4.3% on every clip.
  - XeSS dev: −3.8/−2.3%.
  - NPPD: −5.7/−5.1%.
  - BSDS synthetic: up to −16%.
  - Detail RMSE rises slightly on real renders (+0.1 to +0.5).
- Tile 64 recovers about a third of that.

### L1/L2: predicting the allocation from the input alone

- **L1** (`_p17_predict.py`): input-only features per 32-px tile (band/fine/coarse energies and ratios, P16's m and noise floor, coherence, luma, gradient energy) → oracle log-gain. Leave-one-clip-out R² is −0.19 for ridge (−0.08 for m alone) and −0.68 for an MLP with 5-fold group CV. Feature correlations are ≤ 0.12.
- **The oracle's gains rely on reference-specific information** (where the reference happens to hold more band energy) that a single input frame does not carry. This is the same kind of limit as W20, now for local allocation.
- **L2**, an end-to-end LPIPS-trained allocation network (`_p17_alloc.py`, model `claude_p17_alloc.pt`, ignored), is the stronger test. It converged to a near-constant gain (mean 0.97, std 0.05 across tiles) and gives −0.1 to −0.5% on CGVQD val. **Local allocation is not predictable from the input** at the needed precision; this is recorded as part of W20.

### SL: band-term limit range 3×3 → 5×5 (`LIMIT_R5`, H16 on P16)

FH6 dev −0.2 to −1.4%, but XeSS +0.4 to +1.8%, ALSARR +3 to +10%, NPPD ±. **Rejected**, which reconfirms H16.

### SM / SP: limiter allowance growing with Strength (`LIMIT_SP = (S0, p)`)

The soft limiter is homogeneous: δ(k·u, k·M) = k·δ(u, M). So scaling the allowance by S/S0 equals scaling P16's S0 output linearly. This was checked numerically: SP p=1 vs SM differ by 3×10⁻⁵ codes.
- Linear scaling (SM0.8) beats P16's own high-Strength output on dev at matched intensity 1.25/1.35:
  - FH6 −0.8 to −8.4%.
  - XeSS −0.6/−3.6% (g_mid), +0.1/−1.3% (g_grad).
  - ALSARR −1.7 to −2.0%.
  - Every BSDS family better or equal.
  - Splats +0.6 to +2%.
  - Lower detail RMSE and high-band gain.
- **But the edge probes reject it:** P16 holds step-edge overshoot at 0.65% at every Strength. SP raises it to 4.4% (p=1, S1.2), 6.9% (S1.6) and 22.6% (S3.2), with halos of 0.2–1.7 px and ringing ×8–60 (`claude_p17_probes.json`). The LPIPS gain came with real halos. **Rejected.**
- **SPg (structure-aware):** the extra allowance is granted only where P16's peak gate is open (centre above/below both neighbours on some axis: peaks, ridges, texture). Plateau pixels beside a step edge get none. Edge probes are identical to P16 at every Strength (0.65% overshoot, 0 halo). It is identical to P16 at S ≤ 0.8 by construction. Dev quality at matched 1.25/1.35: FH6 −0.2 to −6%, XeSS −0.2 to −3.2%, NPPD −0.4 to −1.5%, BSDS sharp −3 to −13%, TAA −1.4 to −15.5%, alias ±0.3%. Thin-line peak recovery (`_p17_lines.py`) at S3.2 is 0.762 vs P16 0.682, with halo unchanged at 0.5 codes (USM a1.0 reaches 0.770 with an 8.5-code halo). **Cost:** it lets more pixels exceed the input's 3×3 range (oor), which is how peaks are restored.

### Selection on CGVQD val (`claude_p17_sel_val.json`; 6 clips no P17 step was fitted on)

| Candidate | 1.15 g_mid / g_grad | 1.25 | 1.35 |
|---|---|---|---|
| SPg1.0 | 0 / 0 (identical by design) | −0.5 / −0.4% | −5.7 / −2.6% |
| D r3p2 | −2.8 / −2.8% | −3.7 / −3.6% | −4.0 / −3.8% |
| D r4 | −2.6 / −2.8% | −2.2 / −3.0% | −1.1 / −2.7% |
| **D r3p2 + SPg** | **−2.8 / −2.8%** (CI −3.1 to −1.2 ×10⁻³) | **−4.2 / −4.0%** | **−9.3 / −6.4%** |
| D r4 + SPg | −2.6 / −2.8% | −3.3 / −3.6% | −7.5 / −5.5% |

**Frozen candidate P17c** (HQ) = P16 + band term tangent-smoothed (structure tensor ρ = 1, taps ±3 px along the tangent with weight 1/3 each side, blended by coherence²) + SPg (allowance × (1 + ((S/0.8) − 1)·peak gate) above S0.8). Mirror: `p17_sets.combo(S, ((3.0, 0.33),), 2.0, sp=1.0)`.

## Pre-registered acceptance criteria for P17c (written before any regression-suite run)

Baseline P16 HQ. Targets g_mid ∈ {1.15, 1.25} and g_grad ∈ {1.15, 1.25}; 1.35 is reported for information (above P16's useful range on most clips).

The regression suites are CGVQD test, FH6 test, DLSS test, fresh NPPD/ALSARR and indep. Each was run once for earlier versions and once in the NG cycle. They are **not fresh**, so passing them can only make P17c **"Superior, provisional on fresh data"**.

1. **Real renders** (each CGVQD test family, each FH6 test clip, DLSS test, fresh NPPD/ALSARR):
   - mean relative LPIPS change ≤ −1.0% at both g_mid targets and ≤ −0.5% at both g_grad targets;
   - no family worse than +1.5% at any target.
2. **Real renders at matched g_mid:** mean detail RMSE not worse than +0.1, g_hf not more than 2% above P16, oor not more than 5% above P16.
3. **Synthetic (indep):** mean relative LPIPS change across families ≤ +3%, no family worse than +12%.
4. **Artefacts on dev at matched intensity, not worse than P16:**
   - edge overshoot, halo and ringing;
   - thin-line halo;
   - flat-noise gain;
   - HUD change;
   - FH6 temporal tg_hf and cflick.
5. **Implementation:**
   - GPU parity with the mirror;
   - compile matrix and D3DCompile clean;
   - HQ default timing reported, with no fixed cost bound because quality is first this cycle.

   A cost above +15% at 4K is flagged as an open trade-off for the owner.

Outcomes:
- 1 fails in a single family only: **Specialized**.
- Mixed results: **Equivalent / Inconclusive**.
- Promotion in every case needs a fresh capture set and the owner's decision.

### Directional (D1–D3, in P16's band slot)

- **D1** (B1n with a noise-aware coherence gate): identical to B1n at every gate strength (k 1–16), so noise is not B1n's XeSS failure mode. XeSS dev stays +1.3 to +2.1%. Rejected as a separate idea.
- **D2** (isotropic band; the correction averaged along the structure-tensor tangent at ±1 px, weight t, blended by coherence):
  - FH6 dev −1.0 to −3.7% under both matchings.
  - ALSARR −0.8 to −9.4%.
  - XeSS −0.6 to +0.5%, NPPD +1.1/+1.5% at 1.15.
  - Lower detail RMSE.
  - Edge probes identical to P16; flat-noise gain 1.018 vs 1.020 at S0.8.
- **D3** variants on FH6 dev: taps at ±2 px ("reach2") are best: −2.3 to −3.3% at 1.15 and −5.1 to −5.9% at 1.25, both matchings, every clip, with g_hf ≈ 1.0 at matched g_grad.
- **D4–D6** (`tangent_multi`: tap distances, weights, coherence power, multi-tap): reach 3 px with coherence² ("r3 p2") is the most robust across families on dev:
  - FH6 −2.8 to −5.2%; XeSS −1.0 to −1.2%; ALSARR −3 to −8%; NPPD +0.6 / −1.2 to −2.0%.
  - BSDS sharp +1.7 to +2.1% (g_grad), TAA −0.7 to −1.7%, other BSDS families within ±0.6%.
  - Normal-only bases (B1n) and multi-tap or longer reaches (r4, r5, r246) were not better.

## Regression-suite results for frozen P17c (run once, after the criteria above)

Files: `claude_p17_final_{test,fh6_test,dlss_test,fresh,indep}.json`, verdict `claude_p17_verdict.json` (`_p17_verdict.py`, same family rules as `_ng_verdict.py`). Relative LPIPS vs P16 HQ at matched intensity:

| Family | g_mid 1.15 | g_mid 1.25 | g_grad 1.15 | g_grad 1.25 |
|---|---|---|---|---|
| CGVQD test XeSS | −3.0% | −6.4% | −2.6% | −4.2% |
| CGVQD test NPPD spp | +0.1% | −6.7% (2 clips) | +0.2% | −1.8% |
| CGVQD test NVFRUC | −2.5% | −6.0% | −2.1% | −4.5% |
| FH6 test (3 clips) | −2.1 to −2.8% | −4.4 to −5.1% | −2.8 to −3.6% | −4.7 to −5.6% |
| DLSS test (6 scenes) | −0.3% | −0.1% | +0.1% | +0.9% (scene6 +2.5%) |
| fresh NPPD | +0.9% | n/a | +1.0% | −0.9% |
| fresh ALSARR | −4.9% | n/a | −7.1% | n/a |
| **Real mean / worst family** | **−1.89 / +0.92%** | **−4.72 / −0.06%** | **−2.19 / +0.96%** | **−3.20 / +0.85%** |
| indep (synthetic) mean / worst | −2.43 / −0.07% | −6.58 / −0.28% | −1.43 / −0.10% | −4.04 / −0.20% |

Criteria:
1. Real renders: **pass**.
2. Fidelity and overshoot at matched g_mid:
   - detail RMSE −0.18 / −0.74 and g_hf −1.7 / −4.3%: pass;
   - **oor +0.6% at 1.15 but +8.0% at 1.25 (limit +5%): fail.** The excess comes from the SPg component (SPg alone +7.6%; D alone −0.4%).
3. Synthetic: **pass**.
4. Artefacts on dev at matched intensity (`claude_p17c_{probes,hud,temporal,lines}.json`):
   - Step-edge overshoot, halo, ringing and edge width: identical to P16 at every Strength.
   - Thin-line halo: unchanged at 0.5 codes; peak recovery higher.
   - Flat-noise gain: equal at g 1.2; 1.029 vs 1.031 at 1.25; 1.052 vs 1.090 at 1.34.
   - FH6 temporal: tg_hf 1.416 vs 1.486 and cflick 1.201 vs 1.226 at g 1.25; better at every matched level.
   - HUD change: rms −1.8 to +0.5% and p99 −1.3 to −5.1%, but **the worst-pixel HUD change (max) is 7–23% higher** (e.g. 93.8 vs 78.0 codes at g 1.15). It comes from the tangent taps (D r3p2 alone shows the same max). Located at S0.8 (mean over the 16 composites of each region's maximum change):
     - text glyphs 90.2 vs 77.0 codes, the panel text 74.3 vs 65.9, the subtitle 68.0 vs 59.3, the ring icon 48.7 vs 42.4;
     - the 1 px border (27.2 vs 28.3) and the compass ticks (35.0 vs 36.8) are lower.

     The tangent average concentrates band energy along curved, antialiased glyph strokes. **Mixed.**
5. Implementation: see below.

**Outcome under the pre-registered rules: Equivalent / Inconclusive. P16 stays the production baseline.** P17c is better on LPIPS in almost every real-render family, on temporal stability and on noise gain, but it fails the overshoot limit at 1.25 and raises the worst-pixel HUD change.

Post-hoc observation (not pre-registered, so not evidence of superiority): the D component alone (D r3p2) passes criteria 1–3 on these suites:
- real means −1.89 / −3.86% (g_mid) and −1.73 / −2.64% (g_grad);
- worst family +0.87%;
- oor −0.4%.

Its HUD maximum is also higher. D r3p2 alone is therefore the frozen candidate for the next validation (**P17d** = P17c shader with `ACUITY_LIMIT_GROW=0`), which needs **fresh captures** and a fix or acceptance of the HUD peak.

Competitors (`_p17_comp.py`, `claude_p17_competitors.json`): each competitor setting is compared with P17c interpolated to that setting's own intensity on the same clip.
- CAS, RCAS, NIS, LumaSharpen and AdaptiveSharpen are 10–120% worse on LPIPS at g_mid.
- AdaptiveSharpen 1.0 and NIS 0.5 at g_grad 1.35+ are −10.6% / +1.4% on 9 clips.
- USM at a ≥ 0.75 (g ≥ 1.29) has lower LPIPS on the few clips P17c reaches (n 4–17), with the halos documented before (8.5 codes on the line probe).
- P16 is 0.5–9% worse than P17c at every competitor point.

## Implementation: `bench/experimental/AcuityP17c.fx` (HQ pixel path)

P17a (SPg limiter) plus two full-resolution RGBA16F pre-passes:
- **Gradient:** band term and Sobel gradient ×32.
- **Tensor:** band term and horizontally Gaussian(σ 1, 7 taps) blurred tensor products.

The main pass blurs the tensor vertically (7 point taps), takes the normal angle from the tensor (no atan2), samples the band term bilinearly at ±3 px along the tangent and blends by coherence². Fast, Lite and the compute path keep P16's band term (P17a behaviour). `ACUITY_TANGENT=0` disables the pre-passes; `ACUITY_LIMIT_GROW=0` removes SPg (= P17d).

The harness was extended for this (default behaviour unchanged):
- `gpurun` takes optional full-res passes (`GPURUN_FULLRES`, `GPURUN_FULLRES_SLOTS`, `GPURUN_FULLRES_FLOAT32`).
- `acuity_gpu.fullres_options` wires them in from the generated HLSL's register slots.
- `compile_matrix.py` and `warning_check.py` take an optional variant path and add the pre-pass entries.

GPU parity (`_p17c_parity.py`, 216 cases: HQ/Fast × 4 colour spaces × 9 controls × 3 sizes):
- **Hardware bilinear build:** 206 within allowance. The 10 over are:
  - 5 debug-view-5 (limiter clip ratio) cases at S2.4, 3.2–5.6× the allowance. They come from the 8-bit sub-texel precision of hardware bilinear filtering on the noise calibration image; the image output is within allowance.
  - 5 PQ/HLG cases at S3–4, 1.1–1.8× allowance. This is the same class P17a already shows, and one of them is a Fast case, where P17c is identical to P17a.
- **Exact-interpolation build** (`ACUITY_TANGENT_EXACT=1`, 4 point taps per side, `claude_p17c_parity_exact.json`): 212/216. It leaves the 3 PQ/HLG S4 cases and one debug-5 case at 1.3× allowance. The negative control (P17a mirror) fails 64/64 HQ cases.
- 16-bit vs 32-bit pre-pass textures give identical maxima.

Compiles: 4116 / 0 errors (`claude_p17c_compile.json`; adds the two pre-pass entries for every HQ pixel-path configuration, including D3D9 ps_3_0). D3DCompile: 1340 / 0 warnings (`claude_p17c_warning_check.json`). P17a: 1308 / 0 warnings.

**Timing (RTX 5070, D3D11, interleaved, median of 11).** Files: `claude_timing_p17c.json`; cost split `claude_timing_p17c_split.json` (`_time_p17c_split.py`).

| HQ default | P16 | P17a (SPg) | pre-passes only | P17c |
|---|---|---|---|---|
| 4K | 0.280–0.294 ms | +0.0 to +3% | 0.672 ms | 0.785–0.795 ms (**+171%**) |
| 1440p | 0.124 ms | +2% | – | 0.286 ms (+131%) |
| 1080p | 0.072–0.074 ms | +1 to +2% | 0.141 ms | 0.151–0.157 ms (+109%) |

- HQ fixed (`ACUITY_ADAPTIVE=0`), Fast and Lite carry only P17a's limiter change: −4 to +5%, within the run-to-run spread of these controls.
- Two thirds of the added cost is the two full-resolution RGBA16F pre-passes (+0.38 ms at 4K, mostly memory traffic); the main-pass taps add 0.11 ms.
- **This far exceeds the +15% flag.** For any D-based candidate, the owner must decide the trade-off, or the implementation must change. The expected fix is a single shared-memory compute pass (16×16 tile + 5 px apron: luma → band and Sobel → separable Gaussian tensor → tangent-smoothed band) that writes one R16F/R32F value per pixel. The PS fallback would stay for D3D9/10. This has not been implemented or measured.

## D7: capping the tangent-smoothed band term (after the regression run; dev/val only)

Fix attempt for the HUD-text peak: the smoothed band term may not exceed cap × |the pixel's own band term|, so tangent smoothing can cancel noise but cannot concentrate energy onto a stroke (`p17_sets.tangent_capped`, set `d7`; `claude_p17_d7_{dev,fh6_dev,val,bsds_val,hud}.json`).

- **HUD at matched g 1.12 / 1.15 / 1.2 / 1.25, worst-pixel change:**
  - D r3p2: 79.6 / 93.8 / 108.5 / 122.3 codes;
  - cap 1.25: 66.8 / 80.6 / 103.3 / 121.4;
  - P16: 64.8 / 78.1 / 102.0 / 119.7.

  So the cap brings it within +1 to +3% of P16 (from +7 to +23%). HUD-change rms and p99 stay below P16.
- **Quality vs P16, cap 1.25 (cap 1.0 slightly weaker):**
  - CGVQD val XeSS −2.2 / −2.8% (g_mid 1.15 / 1.25), against D r3p2's −2.8 / −3.7%;
  - FH6 dev −1.8 to −4.1% (D r3p2 −2.3 to −5.3%);
  - XeSS dev −0.9 to −1.1%; ALSARR −7.5 / −8.4%; NPPD +0.4% at 1.15 and −2.5 to −3.6% at 1.25;
  - BSDS sharp 0 / +0.6% (g_mid) and +2.0 / +2.1% (g_grad); other BSDS families ±0.6%.
- **Reading:** the cap keeps about 70–80% of D's gain on real renders and almost removes the HUD-peak regression. It is the stronger basis for the fresh-data candidate, but it was chosen after the regression run, so it carries no validated superiority.

  In the shader: `ACUITY_TANGENT_CAP=125` (percent; default 0 = off, so P17c output is unchanged), one `clamp` in `AcuityTangentBand`. The **P17d + cap** build is `ACUITY_LIMIT_GROW=0` plus `ACUITY_TANGENT_CAP=125`.

  GPU parity against `tangent_capped(cap=1.25)` without SPg (`_p17c_parity.py … d7`, `claude_p17d_cap_parity.json`): 212/216 within allowance. The 4 over are PQ/HLG at S3–4, 1.05–1.8×, the same class as P17a/P17c; the debug-view outliers are gone. D3DCompile: `claude_p17d_cap_warning_check.json`.

## D8: tangent smoothing of the pixel-scale detail term (Tier 1 screening; dev/val only)

D applies tangent smoothing only to the band term. D8 applies the same structure-tensor smoothing to P16's pixel-scale detail term (`candidate_ref.DETAIL_HP`, `p17_sets.tangent_map`; sets `d8`, `d8b`; `claude_p17_d8{,b}_{bsds_val,splat_dev,fh6_dev,dev}.json`). Relative LPIPS vs P16 at g_mid 1.15 / 1.25:

| Variant (r = tap reach, t = weight, p = coherence power) | BSDS sharp | BSDS blur | BSDS TAA | BSDS upscale | Splats (Clothes) | FH6 dev |
|---|---|---|---|---|---|---|
| D8 r2 (t 0.33, p 2) | −20% | +7% | +8% / −8% | +12% / +9% | −4 to −12% | −0.4 to −1.7% |
| D8 r3 | −15 / −16% | +3 to +4% | +1% / −10.5% | +1.4 to +6% | −1 to −5% | – |
| D8 r2 t0.2 p4 | −9.5% | +2% | +0.7% / −7.6% | +3.8% / +0.7% | −1.7 to −5% | −0.2 to −0.9% |
| D8 r2 p8 | −9% | +1.4 to +2.1% | – | +3.6% / +0.3% | −1.4 to −4.3% | – |

- D7 + D8 r2: FH6 dev −2.0 to −5.6%, XeSS dev −3.5% at 1.25, NPPD +1.2% at 1.15. D8 has no effect on ALSARR.
- **Reading:** smoothing the pixel-scale term along edges helps clean edges, real renders and splats, but costs synthetic linear-blur and upscale families, where the pixel-scale term carries isotropic detail that the smoothing removes. Lower weight or higher coherence power trades most of the gain for a smaller loss. Set `d9` (D7 alone, D7 + D8 r2, D7 + D8 soft = t 0.2 p 4) is the selection run on CGVQD val and dev.

## D9–D10: D7 + D8 selection, local tensor, shader builds P17e / P17f (dev/val only, after the regression run)

**Selection (set `d9`, `claude_p17_d9_{val,dev,fh6_dev,bsds_val,splat_dev}.json`), relative LPIPS vs P16 at g_mid 1.15 / 1.25:**

| | CGVQD val XeSS | FH6 dev | XeSS dev | NPPD dev | BSDS sharp | BSDS blur | BSDS upscale | Splats |
|---|---|---|---|---|---|---|---|---|
| D7 cap | −2.2 / −2.8% | −1.8 to −4.1% | −1.1 / −0.9% | +0.4 / −3.6% | 0 / +0.6% | ±0.2% | −0.5 / −0.2% | 0% |
| D7 + D8 r2 | −3.4 / −5.8% | −2.0 to −5.6% | −1.0 / −3.5% | +1.2 / −4.4% | −22 / −21% | +6.9 / +7.5% | +11.6 / +8.9% | −3.9 to −11.5% |
| **D7 + D8 soft** (t 0.2, p 4) | −2.9 / −4.4% | −1.9 to −4.9% | −1.4 / −2.7% | +0.8 / −4.1% | −10 / −9% | +2.2 / +1.7% | +3.4 / +0.4% | −1.8 to −5.1% |

D7 + D8 soft is the selected balance. Artefacts (`claude_p17_d9_{hud,probes,temporal}.json`, matched intensity): HUD worst pixel equals D7 (D8 does not change it); temporal tg_hf and cflick below P16; overshoot, ringing, halo unchanged; noise gain slightly below P16; edge width +0.03–0.07 px at equal Strength.

**D10, local tensor** (`p17_sets.structure_local`, set `d10`): the tensor from the 3×3 Sobel gradients with a binomial [1,2,1]/4 window instead of Gaussian(1), so it can be built in the main pass from the gradient pre-pass and the tensor pass disappears. Against the Gaussian tensor (D7 + D8 soft):
- real renders within ±0.1 percentage points (val XeSS −3.0 / −4.3%, FH6 −1.9 to −4.9%), ALSARR −7.0 vs −7.5%;
- splats better (−3.0 to −8.1% vs −1.8 to −5.1%);
- BSDS blur +3.4 / +3.2% and upscale +5.4 / +2.1% (vs +2.2 / +1.7% and +3.4 / +0.4%); BSDS sharp −12.7 / −9.4%.
- Artefacts (`claude_p17_d10_{hud,probes,temporal}.json`): HUD rms / p99 / max slightly below the Gaussian variant at the same Strength; temporal tg_hf lower; noise gain 1.031 vs 1.033 (S1.2).

**Criterion 1–2 style check on the dev/val real renders** (val, dev, FH6 dev; selection data, not independent):

| | g_mid | mean LPIPS | worst family | Δ detail RMSE | g_hf | oor (worst family) |
|---|---|---|---|---|---|---|
| D7 + D8 soft | 1.15 | −2.45% | +0.79% | −0.21 | −2.5% | −0.3% (+0.3%) |
| | 1.25 | −3.90% | −2.66% | −0.36 | −4.4% | −1.3% (+0.7%) |
| local (P17f) | 1.15 | −2.43% | +0.79% | −0.21 | −2.6% | −0.1% (+0.7%) |
| | 1.25 | −4.10% | −2.75% | −0.33 | −3.0% | 0.0% (+1.5%) |

**Shader** (`AcuityP17c.fx`, opt-in defines; default output unchanged, parity identical to before):
- `ACUITY_TANGENT_DETAIL=1` (D8): the gradient pass also writes the detail term (.w); the main pass reads it bilinearly at ±2 px along the tangent and blends by coherence⁴ (`AcuityTangentDetail`). The tangent frame is computed once per pixel (`AcuityTangentFrame`) for both terms.
- `ACUITY_TANGENT_LOCAL=1` (D10): no tensor pass; `AcuityTangentFrame` builds the tensor from 3×3 gradient-pass taps and the band taps read the gradient pass.
- **P17e** = P17d + cap + D8 (`ACUITY_LIMIT_GROW=0`, `ACUITY_TANGENT_CAP=125`, `ACUITY_TANGENT_DETAIL=1`); **P17f** = P17e + `ACUITY_TANGENT_LOCAL=1`.

| | parity (`_p17c_parity.py`) | D3DCompile | compile matrix | HQ default 4K / 1440p / 1080p (P16 0.27 / 0.12 / 0.072 ms) |
|---|---|---|---|---|
| P17d + cap | 212/216 | 0 warnings | – | 0.78 ms (+178%) / +130% / +115% |
| P17e | 211/216 (new outlier: debug view 5, PQ) | 1340 / 0 | 4116 / 0 | 0.85–0.86 ms (+209–211%) / +165% / +123–126% |
| P17f | 193/216 | 1324 / 0 | 4020 / 0 | 0.63 ms (+130%) / +99% / +93% |

P17f's parity outliers are isolated pixels: on the 131×97 HQ S4 case the mean |diff| is 8.8e-6 and 32 pixels exceed 3e-4 (max 0.23 SDR code), against 3882 pixels and max 0.13 versus the Gaussian-tensor mirror. Storing the pre-pass as fp32 does not remove them (21 over), so they come from float-order sensitivity of the 3×3 tensor direction, not from 16-bit storage. Fast and Lite timing is within ±1.5% of P16 for all builds.

**RGA (Tier 3) of P17d + cap** (`claude_rti_p17d_cap.json`, gfx1100, performance mode): HQ A1 main PS COST / VMEM / VGPRs 468 / 35 / 72 vs P16 397 / 26 / 69, plus GradientPS 96 / 17 / 45 and TensorPS 58 / 8 / 23; Fast, Lite, compute and temporal identical to P16. 28 of 72 runs came from the compilation-equivalence cache.

**Reading:** P17f is the strongest candidate so far: on dev/val real renders about −2.4% (g_mid 1.15) and −4.1% (1.25) LPIPS vs P16 with lower detail RMSE, lower g_hf, no oor increase, and no measured artefact regression. Costs: synthetic linear blur/upscale +2 to +5% (within criterion 3's limits, measured on BSDS val, not indep), and +130% HQ cost at 4K. All of it was selected on dev/val after the regression run, so it carries no validated superiority; promotion needs the fresh captures (W13).

### Pre-registered held-out check of P17f on `splat_test` (written before the run)

`splat_test` (CGVQD num_gaussians, scene Dock, 4 levels) was never used to select D7–D10 (selection used Clothes = `splat_dev`). The P17c fresh run computed Dock rows but its verdict excluded num_gaussians, and no D7–D10 variant was ever evaluated on it. Run once: set `d10` → `claude_p17_d10_splat_test.json`.
- **Consistent:** mean relative LPIPS change of "local D7+D8 soft" (P17f mirror) vs P16 across the 4 levels ≤ 0% at g_mid 1.15 and 1.25, and no level worse than +2%.
- Otherwise **not consistent** with the dev result.
- Either way this is a single, known-limit domain (W15). It is reported as supporting evidence only and cannot promote P17f.

**Result (run once, `claude_p17_d10_splat_test.json`): consistent.** P17f vs P16 at g_mid 1.15: Dock 1000K / 500K / 250K / 125K −2.9 / −1.7 / −0.9 / −0.4% (mean −1.5%); at 1.25: −5.2 / −3.8 / −2.6 / −1.6% (mean −3.3%). Detail RMSE −0.45 to −0.88 at every level; g_hf 0.92–0.93× P16. The Gaussian-tensor variant is smaller at every point (mean −1.1 / −2.5%). This supports the dev result on one held-out domain only.

### P17f cost: band reuse and packed pre-pass (P17g)

Cost split at 4K, HQ default (`claude_timing_p17f_split.json`): P16 0.274 ms; P17f with the tangent work in the main pass stubbed out (pre-pass only) 0.462 ms (+0.19); full P17f 0.634 ms (+0.17 more). Reading the pixel's band term from the pre-pass instead of recomputing it (`ACUITY_TANGENT_REUSE=1`) gives 0.577 ms.

**P17g** (`ACUITY_TANGENT_LOCAL=2`; same algorithm as P17f): the pre-pass computes the 3×3 Sobel tensor from its own 5×5 luma window and stores band term, detail term and the tangent frame as coherence × (cos 2a, sin 2a). The main pass reads one point tap plus the four bilinear tangent taps, and reuses the band term. Border gradients replicate as in LOCAL=1.
- **Parity** (`claude_p17g_parity.json`, mirror `d10`): 196/216 within allowance. Same class as P17f (193/216); worst non-debug ratio 2.5× vs 3.0×.
- **Compiles:** 4020 / 0; D3DCompile 1324 / 0 warnings.
- **Timing** (`claude_timing_p17g.json`): 4K 0.583 ms vs P16 0.275 (+112%; P17f +131%); 1440p +92%; 1080p +84%.

The remaining cost is the full-resolution RGBA16F pre-pass (25 luma taps and an 8-byte write per pixel) plus the tangent taps. Removing that needs a shared-memory compute version, where a 16×16 tile would need about a 6-pixel luma halo.

## Pre-registered regression-suite run for P17f (written before the run)

P17f (mirror "local D7+D8 soft" = D7 cap 1.25 + D8 soft + D10 local tensor, no SPg; shader P17f/P17g) was selected on dev/val after the P17c regression run. Its design was informed by that run (the HUD-peak and oor findings), but no P17f variant has been evaluated on the suites.

Plan: run once on CGVQD test, FH6 test, DLSS test, fresh (num_gaussians excluded as before) and indep (set `ffinal` → `claude_p17f_final_<suite>.json`). Then apply the criteria 1–3 above **unchanged**, with the same verdict code (`_p17_verdict.py`). Criteria 4 and 5 are taken from the dev checks and the implementation results already recorded (`claude_p17_d10_{hud,probes,temporal}.json`, P17f/P17g parity, compiles, timing).

Outcome labels as above, capped at **"Superior, provisional on fresh data"** because the suites are not fresh. A pass does not promote P17f; promotion still needs fresh captures and the owner's decision. A failure is recorded as is. The run is not repeated with adjusted parameters.

### Result (run once; `claude_p17f_final_{test,fh6_test,dlss_test,fresh,indep}.json`, `claude_p17f_verdict.json`)

| | real mean | real worst family | synthetic mean / worst | Δ detail | g_hf | oor |
|---|---|---|---|---|---|---|
| g_mid 1.15 | **−2.76%** | +0.97% (fresh NPPD) | −1.67% / +3.94% | −0.15 | −2.3% | −0.1% |
| g_mid 1.25 | **−5.31%** | −0.36% | −3.83% / +4.16% | −0.24 | −2.9% | −6.0% |
| g_grad 1.15 | −2.63% | +0.82% | −1.60% / +2.90% | | | |
| g_grad 1.25 | −3.92% | +0.58% | −2.82% / +4.13% | | | |

Per family at g_mid 1.15 / 1.25:
- CGVQD test: XeSS −4.3 / −8.4%, path-traced spp +0.5 / −1.9%, frame generation −10.8 / −13.2%;
- FH6 test: clips 05 / 06 / 08 −2.0 / −2.6 / −1.8% and −4.2 / −5.3 / −3.8%;
- DLSS test: −0.5 / −0.4%;
- fresh: NPPD +1.0%, ALSARR −4.3% (1.15 only).

For comparison, P17c: −1.89 / −4.72%, oor +8.0% at 1.25.

- **Criteria 1, 2, 3: pass.**
- **Criterion 4** (dev, matched scene intensity, interpolated on the Strength sweep; `claude_p17_d10_{hud,probes,temporal}.json`):
  - HUD-change rms 3–6% below P16 and p99 1–4% below;
  - HUD worst pixel **+3 to +6% above P16** (g 1.12 / 1.15 / 1.2 / 1.25: 68.3 / 82.7 / 105.5 / 123.1 vs 64.8 / 78.0 / 102.0 / 119.7 codes);
  - FH6 temporal tg_hf 2–3% and cflick 1% below P16;
  - probes at equal Strength: overshoot and halo equal, ringing equal or lower, noise gain lower.

  **Fails on the HUD worst pixel only.**
- **Criterion 5:**
  - parity outliers are isolated float-order pixels, documented;
  - compile and D3DCompile clean;
  - timing reported: P17g +112% at 4K, flagged as an open trade-off (> +15%).

**Outcome under the pre-registered rules: mixed → Equivalent / Inconclusive; not promoted.** The only failed check is the HUD worst-pixel change (W16): +3–6%, against P17c's +7–23%. On every real-render suite, P17f is the strongest candidate measured so far. A fresh-data run remains the only route to promotion; the owner may also decide whether a +3–6% worst-pixel HUD change is acceptable given the lower HUD rms and p99.

### D11: attempts to remove P17f's HUD worst-pixel excess (dev only, after the suite run; not a rerun)

Set `d11` (`claude_p17_d11_{hud,val,fh6_dev,dev}.json`): tighter band cap (1.0× own band term), D8 detail term capped at 1.0× own detail term, and both; local tensor throughout.

| | HUD rms / max at matched scene g 1.12, 1.15, 1.2, 1.25 | val XeSS (g_mid 1.15 / 1.25) | FH6 dev Clip 01 (1.15 / 1.25) |
|---|---|---|---|
| P16 | 8.9 / 64.8, 11.0 / 78.0, 14.3 / 102.0, 17.4 / 119.7 | – | – |
| P17f | 8.4 / 68.3, 10.4 / 82.7, 13.5 / 105.5, 16.6 / 123.1 | −3.0 / −4.3% | −2.1 / −4.2% |
| band cap 1.0 | 8.3 / 68.9, 10.2 / 82.9, 13.4 / 104.7, 16.5 / 122.2 | −2.7 / −3.9% | −1.8 / −3.7% |
| detail cap 1.0 | 8.5 / 68.8, 10.4 / 83.2, 13.6 / 106.2, 16.7 / 123.8 | −2.9 / −4.0% | −2.0 / −4.1% |
| both | 8.4 / 69.2, 10.3 / 83.4, 13.4 / 105.1, 16.6 / 122.9 | −2.6 / −3.6% | −1.7 / −3.6% |

**Reading:** no cap changes the HUD worst pixel at matched intensity (all within ±1% of P17f), and each costs some real-render gain. At equal Strength, P17f's HUD maximum equals or is below P16's (S1.2: 97.3 vs 100.8). P17f only needs a slightly higher Strength to reach the same scene g, because the tangent smoothing removes noise-like high-frequency energy from the scene (g_hf −2 to −3%). The excess is therefore not energy concentrated onto strokes; it is the limiter-bounded peak at a slightly higher Strength. Removing it needs HUD-specific protection, which W16 already documents as unavailable from a single frame without a mask. D11 is rejected and P17f is unchanged.

## Pre-registered fresh-data check on SRGD (written 2026-12-02, before the data was downloaded)

**Status: run once on 2026-12-02 after the owner approved the download; result below.** The 8 archives matched their SHA-256 (LFS oids). The loader needed no change.

**Data.** SRGD GameEngineData (Hugging Face `epishchik/SRGD`, Apache-2.0): Unreal Engine scenes rendered separately at each resolution. Only the `val` archives of SubwaySequencer, RealisticRendering, SunTemple and ASCTeuthisan, at 540p and 1080p (8 files, about 1.1 GiB), go to `bench/ext/srgd/` (ignored). No step of P17 has seen these scenes. Loader: `srgd_data.py`, split `srgd_test`, fixed before download:
- input = 540p render upscaled 2× with torch bicubic (a fixed spatial upscaler at the Performance-mode ratio); reference = the 1080p render;
- 8 frames per scene spread evenly, three 512×512 tiles per frame, aligned and accepted with the FH6 rule (shift ≤ 1 px, low-pass RMSE ≤ 6 codes). `python srgd_data.py` reports acceptance only, without evaluating any method.
- If a scene's tiles fail alignment, or the archive layout does not pair frames by name, the loader is fixed for that reason only and the change is recorded here before any method runs.

**Run once:** set `ffinal` (P16 HQ vs the P17f mirror "P17f HQ", which P17g reproduces) → `research/claude_p17f_srgd_test.json`. Each scene is one family.

**Criteria** (the same thresholds as criteria 1–2 above):
- mean relative LPIPS change of P17f vs P16 across the 4 scenes ≤ −1.0% at g_mid 1.15 and 1.25 and ≤ −0.5% at g_grad 1.15 and 1.25; no scene worse than +1.5% at any target;
- at matched g_mid: mean detail RMSE not worse than +0.1, g_hf ≤ +2%, oor ≤ +5% vs P16.

**Outcomes:**
- **Both pass:** fresh-data support for P17f/P17g on real engine renders. Promotion still needs the owner's decision on the open criterion-4 item (W16, HUD worst pixel +3–6%) and on the HQ cost (+112% at 4K for P17g). The input is a spatial upscale, not temporal-upscaler output, so the evidence is recorded with that limit.
- **Mean criterion fails or any scene is worse than +1.5%:** not supported. P16 stays, and the result is recorded as a limit of P17f.
- **Mixed:** Equivalent / Inconclusive; P16 stays.

### Result (run once; `claude_p17f_srgd_test.json`, `claude_p17f_srgd_verdict.json`)

Tiles accepted (`python srgd_data.py`, before any method ran): SubwaySequencer 15/24 (rejected tiles had shifts up to 53 px, i.e. moving content), RealisticRendering 22/24, SunTemple 24/24, ASCTeuthisan 20/24.

P17f vs P16, relative LPIPS change at matched intensity:

| Scene | g_mid 1.15 | g_mid 1.25 | g_grad 1.15 | g_grad 1.25 |
|---|---|---|---|---|
| SubwaySequencer | −1.0% | −6.4% | −8.9% | not reached |
| RealisticRendering | +1.4% | +1.5% | −0.8% | not reached |
| SunTemple | +4.3% | +2.8% | +2.8% | −6.1% |
| ASCTeuthisan | +4.4% | +5.5% | +4.0% | +4.7% |
| **Mean** | **+2.25%** | **+0.86%** | −0.70% | (2 scenes) |

At matched g_mid: detail RMSE −0.22 / −0.48, g_hf −13 / −16%, oor −1.4 / −2.8% vs P16 (criterion 2 passes).

**Outcome under the pre-registered rules: not supported.** The LPIPS criterion fails: the mean is worse than P16 at both g_mid targets, and three scenes are worse than +1.5%. P16 stays, and this is recorded as a limit of P17f (W13).

Post-hoc observations (not pre-registered, so not evidence either way):
- On this bicubic 2× domain the LPIPS optimum for both shaders lies at much higher intensity (g_mid about 1.35–1.45, Strength 2.4–3.2) than on the temporal-upscaler sets. At those Strengths P17f is lower than P16 in three scenes (e.g. SunTemple S3.2: 0.0635 vs 0.0712).
- P17f removes much more energy near Nyquist here (g_hf −13 to −16%, against −2 to −3% on the earlier real renders). On a spatially upscaled input, that band is mostly interpolation residue. P17f therefore needs more Strength to reach the same g_mid, and below the optimum it trails P16.
- USM σ1 is far worse than both shaders on three scenes (+17 to +30% vs P16).

## S cycle: making P17f robust to spatial upscaling (after the SRGD check; SRGD's 4 scenes are now development data)

### S1: which component loses on SRGD (`claude_p17s_s1_srgd.json`)

On SRGD the D7 band term is inactive: "D7 local" gives exactly P16's output, because 98% of SRGD pixels read fully soft and the band switch then uses the pixel-scale term only. The whole SRGD loss comes from D8, the tangent smoothing of the pixel-scale detail term.

Regional softness m (the band switch's input, `cr.regional`) separates the domains: SRGD m is 1.1–1.7 (10th–90th percentile), while every temporal-upscaler set (CGVQD XeSS, NPPD, ALSARR, FH6, val) is at 0.5–1.1. In very soft regions, the pixel-scale term restores genuine blur, and smoothing it along the tangent removes real detail. In moderately soft regions it mostly answers reconstruction jaggies and noise, which the smoothing helps.

### S2: D8 faded out by regional softness (`p17_sets.soft_gated`; `claude_p17s_s2*_{srgd_test,val,dev,fh6_dev,bsds_val,splat_dev}.json`)

D8 weight = clamp((m1 − m) / (m1 − m0), 0, 1). Mean relative LPIPS vs P16 at matched g_mid 1.15 / 1.25 (worst family):

| Fade m0–m1 | SRGD (4 scenes) | BSDS val (synthetic) | splat dev | val / dev / FH6 dev |
|---|---|---|---|---|
| none (P17f) | +2.25 / +0.86 (+4.4 / +5.5) | −1.00 / −3.00 (+5.4 / +3.2) | −4.39 / −6.91 | −2.97 / −2.56 / −2.13 (1.15) |
| 1.0–1.2 | +0.01 / +0.01 | −0.72 / +0.14 (+0.2 / +1.2) | −1.29 / −1.74 | −2.93 / −2.57 / −2.12 |
| 1.1–1.4 | +0.06 / +0.09 (+0.2 / +0.3) | −1.01 / −0.49 (+0.9 / +1.2) | −2.82 / −4.15 | = P17f |
| **1.2–1.6 (P17h)** | **+0.17 / +0.23 (+0.6 / +0.9)** | **−1.15 / −1.18 (+1.8 / +1.5)** | **−3.83 / −5.88** | **= P17f (identical)** |
| 1.3–1.8 | +0.59 / +0.74 (+1.9 / +2.6) | −1.16 / −1.80 (+2.8 / +1.8) | −4.22 / −6.60 | – |

Selection rule: the largest splat and BSDS gain whose SRGD worst scene stays under +1.0%. That gives 1.2–1.6, **P17h**. On the temporal-upscaler sets the fade is fully open, so P17h's output there is identical to P17f's. On SRGD it does not improve on P16; it removes P17f's loss there.

**Artefacts** (`claude_p17s_s2_{hud,probes,temporal}.json`): HUD and FH6 temporal are identical to P17f, because the fade is open on those frames. The HUD worst-pixel item W16 (+3–6% vs P16 at matched scene g) is therefore unchanged. Probes: overshoot, ringing, halo and noise gain are the same as P17f; on the soft synthetic probes the detail response returns to P16's.

**Shader:** `ACUITY_TANGENT_DETAIL_FADE=1` in `AcuityP17c.fx` (default 0, default output unchanged). One extra bilinear fetch of the regional scale texture scales D8's blend weight. P17h = P17g (`ACUITY_TANGENT_LOCAL=2`) plus the fade; builds are in `bench/ext/p17builds/`.
- **Parity:** `claude_p17h_parity.json` (calibration, mode `s2`) is identical to P17g in all 216 cases. The same 20 cases are over the allowance: the isolated float-order pixels already recorded for P17f/P17g. The calibration images never reach m > 1.2, so `_p17h_soft_parity.py` checks SRGD tiles where the fade is active (`claude_p17h_soft_parity.json`): 0 of 16 over the allowance, max |GPU − mirror| 8.5e-5. P17h − P17g up to 0.075 there, matching the mirror's fade effect.
- **Compile:** `claude_p17h_compile.json` 4020 entries, no failures; `claude_p17h_warning_check.json` 1324 D3DCompile entry compiles, 0 warnings.
- **Timing** (`claude_timing_p17h.json`, RTX 5070, HQ default): 4K P16 0.272 / P17g 0.576 / P17h 0.582 ms (+114% vs P16); 1440p 0.123 / 0.237 / 0.235; 1080p 0.071 / 0.132 / 0.132. The fade costs nothing measurable over P17g. HQ fixed is unchanged at 0.189 ms (4K).

### Pre-registered held-out check of P17h on unused SRGD scenes (written 2026-12-02, before the download)

**Status: run once on 2026-12-02 after the owner approved the download; result below.** All 8 archives matched their SHA-256 (LFS oids), 1.57 GiB.

**Data.** `val-540p` and `val-1080p` of MLDeformerSample, ParticleEffects, StylizedRendering and ActionRPG (the four smallest unused val sets, chosen by size before any content was seen; 8 files, about 1.6 GiB). Split `srgd_holdout`, same loader and acceptance rule as `srgd_test`. Run once: set `sh` → `claude_p17h_srgd_holdout.json`; verdict `python _p17_srgd_verdict.py research/claude_p17h_srgd_holdout.json research/claude_p17h_srgd_holdout_verdict.json "P17h HQ" 0.5`.

**Criteria (P17h vs P16; designed to test robustness, not superiority, on this domain):**
- mean relative LPIPS change ≤ +0.5% at g_mid 1.15 and 1.25 and at g_grad 1.15 and 1.25; no scene worse than +1.5% at any target;
- at matched g_mid: mean detail RMSE not worse than +0.1, g_hf ≤ +2%, oor ≤ +5%.

**Outcomes:**
- **Pass:** the fade holds on unseen spatial-upscale content. P17h replaces P17f as the candidate for fresh temporal-upscaler captures. Its temporal-upscaler evidence is P17f's (identical output there), and W16 remains open.
- **Fail:** the fade does not generalize; P17h is not carried forward.
- Either way, P16 stays until fresh DLSS/FSR/XeSS captures and the owner's decisions on W16 and cost.

#### Result (run once; `claude_p17h_srgd_holdout.json`, `claude_p17h_srgd_holdout_verdict.json`)

Tiles accepted (fixed rule, before any method ran): MLDeformerSample 24/24, ParticleEffects 6/24 (particles differ between the two renders; shifts up to 73 px), StylizedRendering 23/24, ActionRPG 13/24. The rule was not changed after seeing this, so ParticleEffects rests on 6 tiles.

| Scene | P17h vs P16: g_mid 1.15 / 1.25, g_grad 1.15 / 1.25 | P17f vs P16 (information) |
|---|---|---|
| MLDeformerSample | +0.2 / +0.1, +0.1 / −0.4% | +3.5 / +1.8, +1.7 / −5.6% |
| ParticleEffects | −0.0 / −0.0, −0.0 / not reachable | +0.4 / −0.3, −4.1 / – |
| StylizedRendering | +0.1 / +0.2, +0.2 / +0.1% | +2.6 / +3.4, +2.8 / +2.0% |
| ActionRPG | +0.0 / −0.0, +0.0 / −0.0% | +4.1 / +5.3, +4.4 / +2.3% |
| **Mean** | **+0.09 / +0.07, +0.06 / −0.10%** (worst scene +0.2%) | +2.64 / +2.54, +1.21 / −0.45% |

At matched g_mid: detail RMSE −0.00 / −0.01, g_hf −0.3 / −0.4%, oor −0.0 / −0.1% (criterion 2 passes).

**Reading against the pre-registered criteria:**
- Every target that was reached meets the LPIPS criterion: mean at most +0.09%, against a limit of +0.5%, and no scene worse than +0.2%, against +1.5%.
- g_grad 1.25 is not reachable in ParticleEffects for any method: P16 at the maximum Strength 3.2 gives g_grad 1.17. The verdict script therefore labels the run "incomplete" and records `lpips: false`. That flag comes from a completeness requirement in the script that the written criteria do not state. Earlier verdicts (`_p17_verdict.py`) averaged over the families that reach a target; by that rule, every LPIPS criterion passes.
- Both readings are recorded here; the script was not changed after the run.

**Outcome: the softness fade generalizes to unseen spatial-upscale scenes.** P17f's loss replicates there (+2.6 / +2.5%), and P17h removes it (within ±0.2% of P16 in every scene). P17h replaces P17f as the candidate for fresh temporal-upscaler captures. This is robustness evidence, not superiority: on spatial upscaling P17h equals P16. Its gains on temporal-upscaler output are P17f's (identical output there), from suites already used. W16 (HUD worst pixel +3–6%) and the HQ cost (+114% at 4K) remain owner decisions. **P16 stays the production shader.**

## Owner brief (2026-12-02): fresh data, HUD analysis, cost

### Fresh DLSS/FSR/XeSS data search

No public set pairs current DLSS, FSR or XeSS output with a native reference of the same frame, except those Acuity has already used (CGVQD XeSS, FH6 FSR 4.1.1, Dawnwalker DLSS). Two partial alternatives need the owner's action, and the exact capture requirements for a fresh set are in [CAPTURE_GUIDE.md](CAPTURE_GUIDE.md):
- **QRISP** (Qualcomm): DLSS 2.2 and FSR 1.2 outputs with a supersampled reference. It needs the owner to accept Qualcomm's research licence.
- **Arm Neural Graphics Dataset**: one Bistro sequence, 2.6 GiB, plus Arm's NSS tooling.

### W16: what the HUD worst-pixel regression is (`_p17h_hud_analysis.py`, `claude_p17h_hud_analysis.json`, `claude_p17h_hud_crops.png`)

Same synthetic HUD and dev backgrounds as `_w1_hud.py`. Strength is matched to scene g_mid 1.15 / 1.25 (P16 S 0.79 / 1.92, P17h S 0.90 / 2.24), giving 1.85 M HUD pixels (mask dilated 2 px).

| at g_mid 1.15 / 1.25 | P16 | P17h |
|---|---|---|
| HUD change rms (codes) | 10.99 / 17.47 | **10.37 / 16.63** |
| HUD change p99 | 44 / 72 | **43 / 70** |
| HUD change max | **85 / 140** | 93 / 144 |
| LPIPS of the HUD crops vs unprocessed | 0.0104 / 0.0256 | **0.0089 / 0.0221** |

Per pixel, excess = |change P17h| − |change P16|:
- **Distribution:** median 0, p90 1 code, p99 6 / 10, p99.9 15 / 23, max 35 / 87.
- **Higher than P16:** 4.4% / 5.5% of HUD pixels by more than 2 codes, and 1.8% / 3.2% by more than 4.
- **Lower than P16:** 8.9% / 7.4% of HUD pixels by more than 1 code.

**Per element:**
- 1 px border and compass ticks: rms within ±2% of P16.
- Glyph-heavy elements (outlined text, subtitle, panel text, ring icon): rms 2–6% lower, but the largest single excesses, 13–87 codes, are on glyph curves.

**The worst-excess pixel** (35 codes at g 1.15) is on the curve of a panel-text glyph that P16 leaves unchanged. In the crop at 8× zoom (input, P16, P17h, |difference| × 4), the two outputs looked alike to Claude; the owner has not yet judged it. This fits D11: the tangent smoothing carries correction along a stroke into a pixel whose own term is near zero, still bounded by the local-range limiter.

**Reading:** an isolated worst-pixel peak, not a broader artefact. The HUD as a whole changes less, perceptually and in rms/p99, than under P16 at the same scene intensity. Under the brief this is acceptable. W16 itself stays open as the single-frame HUD limit.

### Cost: shared-memory compute pre-pass (`ACUITY_TANGENT_CS=1`, build P17h_cs)

`AcuityGradientCS` computes the packed pre-pass in 16×16 groups:
- It loads a 20×20 luma window and an 18×18 Sobel gradient tile into groupshared memory, about 1.6 loads per pixel instead of 25 fetches.
- It writes the same RGBA16F texture as `AcuityGradientPS`, and the arithmetic is copied from the PS.
- D3D11/12, OpenGL and Vulkan only. D3D9/D3D10 keep the PS pre-pass, so the output is the same everywhere.

Harness: `gpurun` `GPURUN_FULLRES_CS` (compute full-res pass, UAV u0, input t0) and `acuity_gpu.fullres_options`. `compile_matrix.py` and `warning_check.py` use the compute entry on compute-capable targets.

**Checks** (`gpurun.exe` `8d902364…`; build `AcuityP17h_cs.fx` `f8ed3ce4…`, source `AcuityP17c.fx` `de120f1e…`):
- **Equivalence:** P17h_cs vs P17h on 5 real frames (FH6, Dawnwalker DLSS) at S 0.8 / 2.4 / 4: max 0.016 codes, no pixel over 0.5 code (`_p17h_cs_equiv.py`, `claude_p17h_cs_vs_ps.json`).
- **Parity:** `claude_p17h_cs_parity.json` gives the same 20 of 216 cases over the allowance as P17h (per-case max differs by ≤ 2.4e-7). Soft parity on SRGD tiles: 0 of 16 over (`claude_p17h_cs_soft_parity.json`).
- **Compiles:** 4020 compiles, 0 errors, including 32 compute pre-pass entries (`claude_p17h_cs_compile.json`); 1324 D3DCompile entries, 0 warnings (`claude_p17h_cs_warning_check.json`).

**Timing** (`claude_timing_p17h_cs.json`, RTX 5070, D3D11, interleaved), HQ default:

| | P16 | P17h | P17h_cs |
|---|---|---|---|
| 4K | 0.278 ms | 0.591 (+113%) | **0.562 (+102%)** |
| 1440p | 0.124 | 0.235 (+90%) | **0.226 (+83%)** |
| 1080p | 0.073 | 0.133 (+82%) | 0.134 (+83%) |

- HQ fixed, Fast and Lite are within ±1% of P16 (P17h_cs Fast default 4K +2.5%, no pre-pass there: run-to-run noise).
- **Cost split** (`claude_timing_p17h_cs_split.json`; the timing-only build `AcuityP17h_cs_prepassonly.fx` removes the main-pass tangent taps), 4K: P16 0.275, pre-pass only 0.503, full P17h_cs 0.558 ms. About 0.23 ms of the 0.28 ms extra is the full-resolution pre-pass itself (one RGBA16F write and read at 4K), and 0.055 ms is the main-pass taps.

**Remaining options** (each changes output, so each needs the full validation): a narrower pre-pass format, or a half-resolution tensor. Per the brief, these wait until the quality advantage is established on fresh captures.

**Recommendation:** P16 stays the production shader. P17h (or P17h_cs, the same output and up to 5% cheaper at 4K/1440p) is the candidate for the one-time fresh-capture run under criteria to be written before the data is loaded.


### X1: P17h with NG1's LPIPS-trained band kernel (dev/val screen; rejected)

Hypothesis: NG1 (NG cycle) won at matched g_mid but lost at matched g_grad because of extra near-Nyquist energy. D7's tangent smoothing removes near-Nyquist energy along edges, so using NG1's kernel as the D7 base might keep NG1's gain at both matchings. Set `x1` in `p17_sets.py` (`tangent_capped_base`; with P16's kernel it reproduces P17h exactly, max diff 0). Results: `claude_p17x_x1_<split>.json`.

Mean relative LPIPS vs P16 at matched intensity 1.25 (P17h-NG1 / P17h):
- **val XeSS:** g_mid −10.5 / −4.3%, g_grad −7.1 / −4.2%.
- **dev XeSS:** g_mid −4.0 / −2.7%, g_grad −1.7 / −2.3%; NPPD g_mid 1.15 +2.2 / +0.8%.
- **FH6 dev:** g_mid −5.5 to −5.6 / −4.2 to −4.9%; g_grad equal.
- **BSDS val (never used to train NG1):** g_grad TAA +14.1 / −2.3%, sharp +6.2 / −3.5%; blur, noise and upscale worse at both matchings.
- **Splats, SRGD:** identical (the band term is inactive there).

The gains appear only on NG1's own training and selection data (CGVQD dev, FH6 dev, val). Elsewhere the combination repeats NG1's held-out failure. **Rejected.**

### Arm Neural Graphics Dataset (downloaded 2026-12-02 with the owner's approval; not yet used for any method)

`nss/test/test_full_resolution_sample.safetensors`: 2,799,377,044 bytes, SHA-256 `75ba4530…` (= LFS oid), in `bench/ext/arm/nss_test/` (ignored).
- **Content:** Unreal Bistro, 100 frames. Jittered 960×540 linear-HDR colour, depth, motion; native 1920×1080 reference.
- **Licence:** Arm AI Model Community License v1.0. Use and modification are permitted. Any redistribution must carry the licence and its acceptable-use terms, and reverse engineering is prohibited. Nothing from it is committed.
- **Reader:** `arm_data.py` (numpy; no new package).
- **Conventions, measured on the reference frames only:** motion and jitter are stored (y, x); the previous frame is sampled at p − motion (warp error 0.006 vs 0.031 unwarped); the low-res sample of pixel (i, j) lies at its centre + jitter.

**Input domain.** The data holds no upscaler output, so the input has to be made. Acuity's own textbook TAAU (`arm_data.taau`) is fixed in the file:
- Gaussian splat of the jittered samples;
- bicubic history reprojection;
- 3×3 min/max clamp;
- confidence blend;
- display transform sRGB(Reinhard(exposure·x)) on both input and reference.

It is aligned with the reference (shift ≤ 0.15 px) and 3.5 dB PSNR above bicubic, and 23 of 24 tiles pass the FH6 rule. But it **reads soft**: median regional m is 1.12–1.37 across splat widths, against 0.57 for the native reference and 0.5–1.1 for real DLSS/FSR/XeSS output. A sharpener run on it would test a blurry-TAA domain where P17h's band term is inactive, not the DLSS/FSR domain where its advantage would have to show. **No sharpener has been run on this data.** It is kept fresh for a realistic upscaler: Arm's NSS through `ng-model-gym`, which needs the owner's approval (CAPTURE_GUIDE.md).


### X2: P17h with a band-term gain (W16 screen; rejected)

Hypothesis: P17h's HUD worst-pixel excess comes from the extra Strength (+14%) it needs to reach the same scene g. A band-term gain k (set `x2`, `_p17h_k`) would then supply that intensity from the band term alone. Results: `claude_p17x_x2_<split>.json`, `claude_p17x_x2_hud_k<k>.json`.
- **Dev LPIPS vs P16 at matched 1.25, P17h → k 1.15 → k 1.3:**
  - val g_mid −4.3 → −4.8 → −5.1%;
  - BSDS sharp −5.7 → −9.8 → −12.9%;
  - FH6 dev unchanged;
  - NPPD g_mid −1.7% at k 1.3, and BSDS upscale g_grad +1.5 → +1.8 → +2.1%.
- **HUD at matched scene g 1.15:**
  - max 85 (P16) / 93 (P17h) / 96 / 99 codes;
  - share of HUD pixels more than 4 codes above P16: 1.8 / 2.6 / 3.2%.
  - At k 1.3, Strength at matched g is below P16's (0.75 vs 0.79), yet the peak is higher.

**The hypothesis is falsified:** the glyph-edge peaks come from the tangent-smoothed band term itself, not from Strength. X2 trades HUD peaks for small dev gains. **Rejected;** P17h stays the only candidate.

### Pre-registered fresh-data run: P17h vs P16 on Arm NSS output (written 2026-12-02, before any sharpener ran on this data)

**Input.** Arm's Neural Super Sampling, run on the Arm Bistro test sequence:
- 960×540 → 1920×1080, 100 frames;
- NSS v1.0.1 high, fp32 weights `nss_v1_0_1_high_fp32.pt` (SHA-256 `988530ba…`, = Hugging Face LFS oid);
- `ng-model-gym` from GitHub commit `55b5b77d`, PyTorch processing backend, CPU (`_nss_run.py`);
- downloads and install approved by the owner.

This is a real, current temporal upscaler on a scene no Acuity step has seen.

**Reference and display.** NSS's own reference: native 1080p in NSS's tonemapped space (Reinhard of exposure · linear). Clarified while NSS ran, still before any sharpener: NSS's loader uses exp(`dataset.exposure`) = exp(2) from Arm's config template, not the file's per-frame value. Its saved reference equals Reinhard(e² · linear) of the dataset frames (max error 0.0002), and batch i is frame i. NSS is kept at Arm's template settings. Input and reference both go through the sRGB OETF, then 8 bit.

**Split `arm_nss`** (`arm_data.load_nss`, fixed before any method ran):
- 8 frames evenly spaced over 20–99 (`EVAL_FRAMES`);
- the three 512² tiles of `srgd_data.TILES`;
- FH6 acceptance rule (shift ≤ 1 px, low-pass RMSE ≤ 6 codes).

**Domain gate (checked before any method).** The NSS output's median regional m must lie within the temporal-upscaler range seen so far (≤ 1.1). Otherwise the run is not made and the reason is recorded.

**Run once:** set `sh` (P16 HQ, P17h HQ, P17f HQ for information, USM) → `claude_p17h_arm_nss.json`.

**Criteria (P17h vs P16, mean relative LPIPS at matched intensity):**
1. The mean over g_mid 1.15, 1.25 and g_grad 1.15, 1.25 is ≤ −1.0%, and none of the four is above +0.5%.
2. At matched g_mid: detail RMSE not worse by more than +0.1, g_hf ≤ +2%, oor ≤ +5%.

**Outcomes:**
- **Supported:** 1 and 2 pass. P17h is then superior on one fresh scene from a current neural upscaler, consistent with the earlier suites. That is still one scene: promotion also needs the owner's acceptance of the HQ cost (about 2× P16 at 4K with the compute pre-pass) and of the W16 HUD worst-pixel excess.
- **Not supported:** 1 or 2 fails. P16 stays, and the result is recorded as a limit of P17h.

### Result (run once; `claude_p17h_arm_nss.json`, `claude_p17h_arm_nss_verdict.json` from `_p17h_nss_verdict.py`)

**Gate:** NSS output median regional m 0.92 (p10 0.72, p90 1.24) ≤ 1.1, so the run was made. 22 of 24 tiles accepted.

| P17h vs P16 | g_mid 1.15 | g_mid 1.25 | g_grad 1.15 | g_grad 1.25 |
|---|---|---|---|---|
| relative LPIPS | **+0.84%** | −5.75% | +0.37% | −4.00% |
| detail RMSE | −0.76 | −1.80 | −0.67 | −1.19 |
| g_hf | −3.9% | −4.8% | | |
| oor | −0.4% | −1.1% | | |
| *P17f (information)* | +0.74% | −7.22% | +0.18% | −5.37% |
| *USM 1.0 (information)* | +6.99% | −9.79% | +5.79% | −6.20% |

- **Criterion 1 fails:** the mean of the four is −2.13% (≤ −1.0% passes), but g_mid 1.15 is +0.84%, above the +0.5% limit.
- **Criterion 2 passes:** at matched g_mid, detail RMSE is lower (better), and g_hf and oor are lower.
- **Outcome: Not supported. P16 stays.**

**Reading (not part of the criteria):**
- At low intensity (g ≈ 1.15), the strength where P16's LPIPS is lowest on this scene, P17h is slightly worse. At each method's best Strength the absolute LPIPS ties: P16 0.0655 at S0.8, P17h 0.0655 at S1.2.
- P17h's gain appears only at higher intensity (g 1.25), past both methods' LPIPS optimum. There, even USM beats P16 (−9.8%). So at 1.25 the comparison partly measures which method is penalised less for over-sharpening, not better restoration.
- Detail RMSE is lower at every target. That is consistent with the earlier suites, but on this scene it does not turn into a perceptual gain at the optimum.
- One scene, one upscaler. Together with the SRGD held-out result (P17f: not supported on spatial upscaling; P17h: consistent), this is the second fresh-data check that did not show the pre-registered superiority.

### Y1: why P17h does not gain at moderate intensity on NSS output (after the run; Bistro NSS is now development data)

**Components** (`claude_p17y_s1_arm_nss.json`, set `s1`; relative LPIPS vs P16 at g_mid 1.15 / 1.25, g_grad 1.15 / 1.25):
- D7 (directional band term) alone: +0.3 / +1.5 / +0.2 / +0.3%. Slightly worse everywhere: on neural-upscaler output, smoothing the mid-band boost along edges does not help.
- D8 (tangent-smoothed pixel-scale term) alone: +0.5 / −7.8 / +0.1 / −5.5%. This term carries all of the gain at g 1.25, and it is neutral at 1.15.

**Headroom** (`_p17y_oracle.py`, `claude_p17y_oracle_arm_nss.json`). The MSE-optimal luma correction is fitted in-sample on all 22 tiles, as a global D4 7×7 kernel and as a RAISR-style structure-hashed 5×5 kernel, and swept in gain:
- **It barely sharpens.** At a = 1 the global kernel reaches only g_mid 1.056, and its high-frequency gain is 0.23× P16's at the same g.
- **It lowers detail RMSE only modestly:** 35.17 → 33.94, at best −3.5%.
- **It makes LPIPS worse than the unprocessed input:** 0.0979 vs 0.0858. The hashed kernel gives 0.1016.
- **By contrast, every sharpener raises detail RMSE while lowering LPIPS.** P16 S0.8 gives LPIPS 0.0655 with detail 37.54; USM gives 0.0691.

**Reading.**
- On this NSS output, almost no genuine linear-recoverable detail is left. The perceptual gain from sharpening (0.0858 → 0.0655) is contrast that LPIPS rewards, not restored information.
- At the LPIPS optimum, P16 and P17h therefore compete on how well they place that contrast. P17h's lower detail RMSE at matched g (−0.76) means its added contrast deviates less from the reference. On this scene, though, that does not lower LPIPS at g 1.15.
- A sharpener cannot show the pre-registered LPIPS superiority over P16 at moderate intensity on such output. Only a different reference-quality trade-off, or more scenes, could decide it.
- No candidate was tuned on this data: anything selected on Bistro would be overfitted to the one scene used for the verdict.

### Z1: P17h without D7 (dev/val screen; `claude_p17z_z1_{val,dev,fh6_dev,bsds_val,splat_dev}.json`; rejected)

The question: does D7 earn its place, given that it was slightly negative on NSS? Z1 is P17h minus D7 (P16 plus the faded D8 only), compared with full P17h; relative LPIPS vs P16 at g_mid 1.15 / 1.25.
- **XeSS val:** −0.8 / −2.0% vs P17h's −3.0 / −4.3%.
- **XeSS dev:** −0.4 / −2.2% vs −1.5 / −2.7%.
- **FH6 dev:** about −0.2 to −1.0% vs −1.9 to −4.9%.
- **Shading-budget clip:** 0.0% vs −7.0%.
- **BSDS TAA:** +3.0% at 1.15 vs −1.3%.
- **Splats:** equal.
- **BSDS sharp:** slightly better (−9.8 / −9.3% vs −8.9 / −5.7%).

D7 carries most of P17h's gain on real temporal-upscaler development sets, so its small loss on Bistro NSS is specific to that scene or upscaler, not a general flaw. Rejected; P17h unchanged.

## Pre-registered fresh-data run: P17h vs P16 on QRISP (written 2026-12-02, before any QRISP file was downloaded)

**Data.** Qualcomm QRISP (research licence; downloaded by the owner):
- the three test scenes, Abandoned School, Spaceship Demo and Seaport, or whichever scenes the download instructions name as the test split;
- each scene's DLSS 2.2 and FSR outputs as input;
- QRISP's high-resolution reference of the same frames as reference.

**Fixed before any method runs:**
- **Frames:** 8 frames per scene, evenly spaced over each sequence after its first 20 frames.
- **Tiles:** 512² tiles at fixed positions, the `srgd_data.TILES` scheme scaled to the frame size. Each tile must pass the FH6 acceptance rule (shift ≤ 1 px, low-pass RMSE ≤ 6 codes after phase alignment).
- **Display:** QRISP's own display format, 8-bit, or sRGB-encoded at 8 bits if the frames are linear.
- **Families:** one per scene and upscaler, so 6 in all.
- **Loader:** written only once the layout is known; the input and reference files are read only through it. The acceptance report (no method) is recorded before the run.

**Domain gate.** The median regional m of each family's input must be ≤ 1.1. Families that fail are dropped from the verdict, with the reason recorded. The run needs at least 4 families that pass.

**Run once:** set `sh` (P16 HQ, P17h HQ, P17f HQ for information, USM) → `claude_p17h_qrisp.json`; verdict script → `claude_p17h_qrisp_verdict.json`.

**Criteria** (P17h vs P16, relative LPIPS at matched intensity):
1. **LPIPS:**
   - the mean over families is ≤ −1.0% at g_mid 1.15 and 1.25, and ≤ −0.5% at g_grad 1.15 and 1.25;
   - no family is above +1.5% at any of the four targets;
   - the mean over families is not above +0.5% at any target.
2. **Detail and artefacts** (mean over families at matched g_mid): detail RMSE not worse by more than +0.1, g_hf ≤ +2%, oor ≤ +5%.

**Outcomes:**
- **Supported:** 1 and 2 pass. Promotion is then proposed to the owner, together with the costs: about 2× P16's HQ time at 4K with the compute pre-pass, and the W16 HUD worst-pixel excess. The owner decides.
- **Not supported:** 1 or 2 fails. P16 stays, and the result is recorded. P17h is then not proposed again without a new algorithm.

**Data details fixed 2026-12-02, after the download and before any frame was read** (only the archive listing and the paper were consulted; `qrisp_data.py`):
- **Layout:** `QRISP/TestSet/<Scene>/1080p/{DLSS2, FSR, Enhanced, Native}/<segment>/<frame>.png`. The scenes are AbandonedSchool (2 segments), SpaceShipDemo (2) and SeaPort (1), 300 frames per segment.
- **Input:** `DLSS2` (DLSS 2.2.11 in Unity) and `FSR`. The paper states FSR 1.2, which is a *spatial* upscaler with built-in RCAS sharpening, not a temporal one. Its families still enter under the same rules; the domain gate decides.
- **Reference:** `Enhanced`, the paper's target: 2160p with MSAA ×8, downsized 2× to 1080p. `Native` has no anti-aliasing and is not used.
- **Format:** 8-bit PNG used as stored; the paper does not state the colour encoding. No conversion; alpha dropped.
- **Frames:** per scene, 8 frames spread evenly over the sorted (segment, frame) pairs present in all three folders with frame index ≥ 20. Both upscalers use the same frames.
- **Tiles:** `srgd_data.TILES`, three 512² tiles with 16 px margins, under the FH6 acceptance rule.
- **Families:** 6 (scene × upscaler).
- **Order:** the acceptance report and domain gate (`python qrisp_data.py` → `claude_qrisp_acceptance.json`) run first. Then set `sh` runs once → `claude_p17h_qrisp.json`, and `_p17h_qrisp_verdict.py` applies the criteria over the families that pass the gate → `claude_p17h_qrisp_verdict.json`.

### Result (run once; `claude_qrisp_acceptance.json`, `claude_p17h_qrisp.json`, `claude_p17h_qrisp_verdict.json`)

**Gate:** all 6 families pass (median m 0.60–0.93). 101 of 144 tiles accepted (13–20 per family); the rejected tiles exceed the low-pass limit, none the shift limit.

| P17h vs P16 (relative LPIPS) | g_mid 1.15 | g_mid 1.25 | g_grad 1.15 | g_grad 1.25 |
|---|---|---|---|---|
| AbandonedSchool DLSS 2 | +1.7% | +2.2% | +1.4% | +1.9% |
| SpaceShipDemo DLSS 2 | +2.8% | −0.2% | +1.5% | −1.0% |
| SeaPort DLSS 2 | +2.5% | +1.8% | +1.6% | +1.9% |
| AbandonedSchool FSR 1.2 | −0.4% | −1.0% | −0.5% | −0.9% |
| SpaceShipDemo FSR 1.2 | −0.7% | −1.8% | −0.9% | −1.7% |
| SeaPort FSR 1.2 | −0.9% | −0.9% | −1.0% | −1.0% |
| **Mean (6)** | **+0.81%** | **+0.00%** | **+0.35%** | **−0.13%** |
| worst family | +2.76% | +2.24% | +1.63% | +1.88% |

- **Criterion 1 fails on every target:** no mean reaches its limit (−1.0 / −0.5%), and the worst family exceeds +1.5% at every target.
- **Criterion 2 passes:**
  - detail RMSE −0.19 / −0.35;
  - g_hf −3.3% at both targets;
  - oor −0.5 / +0.3%.
- **Outcome: Not supported. P16 stays.** Under the pre-registered rule, P17h is not proposed again without a new algorithm.
- **For information:** P17f gives the same numbers (the D8 fade is inactive at this softness). USM 1.0 is +3 to +10% worse than P16 in 5 of 6 families.

**Reading (not part of the criteria):**
- **P17h loses on DLSS 2.2, the temporal upscaler (+1.4 to +2.8% in most cells), and gains slightly on FSR 1.2 (−0.4 to −1.8%).** FSR 1.2 is a spatial upscaler whose output already carries RCAS sharpening. This is the opposite of the earlier development pattern, where P17h's gains were on temporal-upscaler output.
- **Across the three fresh-data checks**:
  - SRGD for P17f, then Arm NSS and QRISP for P17h;
  - the edge-tangent design consistently lowers detail RMSE and g_hf at matched intensity;
  - it has not lowered LPIPS against an independent reference on unseen upscaler output.
- **The development gains (XeSS, FH6, splats) have not generalised.** The likely cause is selection on those sets: over many P17 steps, the directional terms were tuned on them.

## Pre-registered owner-capture run: P17h vs P16 on Stalker 2 DLSS vs DLAA (written 2026-12-02, before any capture exists)

**Withdrawn by the owner (2026-12-02), before any capture was taken:** the QRISP run above is the validation instead. No Stalker 2 capture exists or will be used for this verdict.

**Capture setup** (installed in the game with the owner's request):
- ReShade 6.8.0, 2560×1440, HDR10 output through RenoDX.
- Per spot: four DLSS shots, one per test preset (P16 / P17h at default and at strong Strength). Each shot has `SaveBeforeShot`, and the Before PNG is the clean DLSS frame. One DLAA shot follows, with its Before PNG as the reference.
- Pairs are made by capture order: the first DLSS Before of each spot is paired with the next DLAA Before.
- The other three DLSS Befores of a spot are used only to check that the scene was static: the input is rejected if they differ from the first by more than 1 code RMS.

**Fixed before any capture is loaded:**
- **Display space:** if the PNGs are PQ-encoded, both input and reference are converted with the same fixed curve to an SDR display image: PQ → linear nits → divided by 203 (RenoDX game nits) → clip to [0, 1] → sRGB OETF → 8 bit. This conversion is chosen before any method runs and is not tuned afterwards.
- **Tiles and acceptance:** 512² tiles on a fixed grid. FH6 acceptance rule (shift ≤ 1 px, low-pass RMSE ≤ 6 codes). The acceptance report (no method) is recorded first.
- **Families:** one per spot; at least 6 accepted spots are needed. The domain gate (median regional m ≤ 1.1) is applied per spot.
- **Run once** (set `sh`) → `claude_p17h_stalker2.json`, verdict → `claude_p17h_stalker2_verdict.json`.

**Criteria and outcomes:** identical to the QRISP run above (criteria 1 and 2 over spots instead of scenes).
- This is one game. A "Supported" result here counts toward the CAPTURE_GUIDE requirement of at least 2 games; it does not by itself justify promotion.
- The offline P16 / P17h re-runs at matched intensity on the Before images are this run itself. The in-game After shots are for the owner's visual judgement only and enter no criterion.

## Development cycle on QRISP (2026-12-02, after the QRISP run; QRISP and Arm NSS are now development data)

**Y2 components** (`claude_p17y_s1_*.json`, `_p17y_evidence.py` → `claude_p17y_evidence_s1.json`; mean relative LPIPS vs P16 at g_mid 1.15 / 1.25):
- **D8** (tangent smoothing of the detail term) causes the losses on fresh temporal-upscaler output: QRISP DLSS +0.6 to +2.8%, and it is neutral on NSS at 1.15.
- **D7** (directional band term) alone: QRISP −0.4 / −0.3% (0 of 24 cells above +1.5%), NSS +0.3 / +1.5%, XeSS val −2.2 / −2.3%, FH6 dev −1.9 / −3.8%, inactive on splats and SRGD.

**QRISP headroom** (`claude_p17y_oracle_qrisp.json`): the in-sample MSE-optimal linear and hashed corrections *blur* (g_mid 0.87–0.94). DLSS 2.2 / FSR 1.2 output already has more mid-band energy than the 2160p-MSAA reference, yet LPIPS keeps improving with sharpening. On this data, LPIPS gains measure perceptual contrast, not recovered detail.

**F1: band kernel q** (`set_f1`, `claude_p17y_f1_*.json`):
- A finer band (q 0.12) wins at g 1.15 on every QRISP family (−0.6 to −2.1%), but loses on NSS at g 1.25 (+7.4%).
- A coarser band (q 0.26–0.32) wins at g 1.25 (NSS −2.7 / −5.1%), but loses at 1.15.
- The preference follows intensity, not regional softness.

**F2: q rising with Strength** (`set_f2`, `q_of_s`; zero shader cost, since q becomes a function of the Strength uniform). Selected on QRISP + NSS:
- F2c (q 0.12 at S ≤ 0.8 → 0.30 at S ≥ 2.4): QRISP −1.0 / −0.1 / −0.9 / −0.0%, NSS +0.2 / −2.6 / +0.1 / −0.8%, no cell above +1.5%.
- F2a (0.12 → 0.26 over S 0.8 → 2.0) is similar.
- **Check on the sets not used for selection** (val, dev, fh6_dev, bsds_val, splat_dev, srgd_test → `claude_p17y_f2_*.json`, `claude_p17y_evidence_f2_check.json`): **F2 does not generalise; rejected.**
  - F2c on the sets not used for selection: XeSS val +1.8 / +1.9%, BSDS val +2.5 / +0.2%, dev +0.1 / +0.1%, FH6 dev +0.1 / +0.4%, splats and SRGD 0.0%.
  - Its small gain on QRISP + NSS is not supported elsewhere, so P16's fixed q 0.2 stays.
- Next direction: open. Neither the P17 terms nor the band schedule beat P16 consistently across all evidence sets.

**Y3: limiter variants on all eight evidence sets** (`claude_p17y_{sl,sp}_*.json`, `claude_p17y_evidence_{sl,sp}.json`; relative LPIPS vs P16 at g_mid 1.15 / 1.25):
- **SL (band-term limit range 3×3 → 5×5):**
  - gains at g 1.25: NSS −0.8 / −1.6%, FH6 −0.7 / −1.2%, BSDS val −1.1 / −1.8%;
  - loses at g 1.15: dev +3.6% (2–3 families above +1.5%), QRISP +0.1 / +0.3%.
- **SP (limiter allowance growing with Strength above S 0.8):**
  - neutral at g 1.15 by construction;
  - gains at g 1.25: NSS −5.7 to −7.0%, BSDS −2.6 to −3.8%, val, dev and FH6 −0.6 to −1.0%;
  - loses at g 1.25: QRISP +0.5 to +0.9%, splats +0.7 to +0.9%, SRGD +0.2 to +0.3%;
  - its gain comes from allowing more overshoot, the reason P17c failed its overshoot criterion.
- **Neither is consistent across the evidence.** Rejected.

**Conclusion of the cycle.** Every change to P16's allocation tried in P17 and in this cycle trades gains on some upscalers, content or intensities for losses on others:
- the directional terms D7 and D8;
- the band frequency, fixed or Strength-dependent;
- the limiter range and allowance.

No variant is better on the totality of evidence (eight sets, three of them unseen when first used). Within this architecture, P16 sits at a balanced point. P16 stays. A further gain probably needs a different class of method, not a re-allocation of the current terms.

**Y4: local selection between P16 and D7** (`_p17y_select.py`, `claude_p17y_select.{json,log}`). Each method is matched to g_mid per family; per 512² tile the LPIPS difference is measured, and a cue threshold is chosen on five sets and applied to the sixth (leave one set out).
- **Selection headroom:** the per-tile oracle gain over P16 is −0.1% (NSS) to −3.6% (FH6), only slightly beyond D7 everywhere.
- **At g 1.25, regional softness m predicts the winner:**
  - "D7 where tile median m < ~0.9" is chosen in every fold (thresholds 0.89–0.96);
  - held-out results: QRISP −0.58%, NSS −0.29%, val −1.91%, dev −1.19%, FH6 −3.61%, BSDS −0.44%.
- **At g 1.15 the chosen rule is "D7 almost everywhere"**, held-out NSS +0.22%. Coherence and spectral-slope cues are weaker.

**J1 / P17j: D7 faded out per pixel by the m map** (`d7_faded`, `set_j1`, `claude_p17y_j1_*.json`, `claude_p17y_evidence_j1.json`; fades 0.8→0.95, 0.85→1.0 and 0.9→1.05). Relative LPIPS vs P16 at g_mid 1.15 / 1.25 / g_grad 1.15 / 1.25 for fade a:
- QRISP −0.3 / −0.2 / −0.5 / −0.3
- NSS +0.2 / +0.8 / +0.2 / +0.3 (D7 everywhere: +1.5 at g_mid 1.25)
- val −2.1 / −2.2 / −2.2 / −2.7
- dev −2.6 / −0.6 / −1.6 / −1.3
- FH6 −1.9 / −3.8 / −2.4 / −3.5
- BSDS −0.5 / +0.7 / −0.2 / +0.2 (4 of 24 cells above +1.5%)
- splats and SRGD 0.0

The per-pixel fade recovers only part of the tile oracle: inside band-term regions, m is mostly below 0.9.

**Assessment.**
- The gains are on val, dev and FH6 dev, the sets on which D7 was originally selected.
- On the two sets never used to select D7 (QRISP and NSS), the mean effect is about zero: −0.3% vs +0.2 to +0.8%.
- The HQ cost is about 2× P16's at 4K.
- **Not a meaningful, unbiased overall improvement. P16 retained.** P17j is the cleanest member of the D7 family and is kept as a mirror only (no shader build).

### E1: edge-profile restoration with a shock filter (new method class; Tier 1, development data; written before the run)

No earlier cycle tried a non-linear edge-profile method: every candidate so far is a linear high-pass in some form (band, directional, learned kernel, deconvolution), then gated and limited.
- **Method** (`p17_sets.shock_term`, set `e1`): on coherent edges, P16's band term is replaced by one explicit shock-filter step (Alvarez–Mazorra).
  - The step is (3×3 max − y) where the second derivative along the gradient of the Gaussian-smoothed luma is negative, and (3×3 min − y) where it is positive.
  - It steepens the edge profile toward the local extremes and cannot leave the 3×3 range.
  - Weight = local-tensor coherence^p. P16's gate, noise support, Nyquist protection and limiter are unchanged.
- **Variants:** κ (step scale) 0.5 and 1; p 1 and 2; σ 1 and 2; a cap of 1.25 × |band|.
- **Read-out:** `_p17y_evidence.py` on all eight sets (matched intensity vs P16).
- **Selection rule (fixed before the run):** a variant goes to Tier 2 only if:
  - its mean is ≤ 0 at all four targets on every real-render set except at most one;
  - including QRISP and NSS, on which no earlier directional method gained;
  - and no set's mean is above +1.0%.

**Result** (`claude_p17e_e1_<set>.json`, `claude_p17y_evidence_e1.json`). Relative LPIPS vs P16 at g_mid 1.15 / 1.25 / g_grad 1.15 / 1.25:

| Set | E1 κ1 (uncapped) | E1 κ1 cap 1.25 |
|---|---|---|
| QRISP | +2.4 / +4.4 / +2.1 / +3.9 | −0.7 / +0.3 / −0.8 / +0.1 |
| NSS | +8.7 / +0.6 / +8.5 / +5.4 | +0.1 / +0.5 / +0.1 / +0.7 |
| val | +6.1 / +7.0 / +8.8 / +10.5 | −0.2 / −0.6 / +0.0 / −0.0 |
| dev | +4.1 / +7.4 / +6.4 / +10.0 | −2.8 / −0.4 / −0.9 / +0.4 |
| FH6 dev | +1.3 / +2.9 / +1.8 / +2.6 | −0.6 / −1.5 / −0.7 / −1.5 |
| BSDS | +8.9 / +3.7 / +12.8 / +9.3 | +0.3 / −0.3 / +1.3 / +1.1 |
| splats, SRGD | about 0 | 0.0 |

- κ 0.5 is better than κ 1 but still worse than P16. p 1 is worse than p 2, and σ 2 is far worse (+9 to +27%).
- **Every variant fails the selection rule.** The capped variant comes closest but is still positive on NSS at all four targets and on QRISP g_mid 1.25, and +1.3% on BSDS. **Rejected; no Tier 2.**
- **Reading:** at matched intensity, LPIPS prefers P16's USM-type profile (contrast on both sides of the edge) to a halo-free steepening of the transition.
  - This agrees with W20: on game output, sharpening restores perceptual contrast, not the reference's edge profile.
  - Only once the cap pulls E1 back toward P16's band term (about 1.25 × |band|) does it reach parity.

### M1: causal multi-frame fusion before P16 (new class; Tier 1 information test on QRISP, development data)

- **Question:** do earlier frames give P16 more genuine detail?
  - ReShade exposes colour and (where the game allows) depth, but no engine motion vectors, so the motion is estimated from the input frames themselves.
  - DIS optical flow (OpenCV) aligns each of the N previous frames to the current one (bicubic warp).
  - Pixels are rejected when the forward-backward flow error is ≥ 0.5 px, and weighted by exp(−(|Δluma| / τ)²).
  - The weighted average is then sharpened by P16, with matched mid-band gain relative to the single input frame.
- **Script and outputs:** `_p17m_multiframe.py`; `claude_p17m_m1_qrisp.{json,log}` (N 4, τ 0.03) and `claude_p17m_m1b_qrisp.{json,log}` (N 2, τ 0.015).
- **Result (fused vs single, relative LPIPS, mean of 6 families):**

| Run | g_mid 1.0 | g_mid 1.15 | g_mid 1.25 |
|---|---|---|---|
| m1 (N 4, τ 0.03) | +4.6% | +0.2% | −1.1% |
| m1b (N 2, τ 0.015) | +2.0% | −0.7% | −1.2% |

  - Gains are larger on FSR 1.2, a spatial upscaler (m1: −3 to −5% at g_mid 1.15 on two of three scenes).
  - DLSS output is worse at g_mid 1.0–1.15. DLSS has already accumulated these frames, and warping and averaging blur it.
  - Band-pass detail RMSE does not improve (+0.00 to +0.13 codes). The LPIPS gain comes from suppressing aliasing and noise before sharpening, not from recovered detail.
- **Single-frame control** (`MODE bilat`: a 5×5 bilateral filter in place of the fusion; `claude_p17m_bilat{0.015,0.03}_qrisp.*`):
  - τ 0.015 gives −0.0 / −1.4 / +1.4% at g_mid 1.0 / 1.15 / 1.25, with higher detail RMSE (+0.03 to +0.21).
  - At g_mid 1.25, multi-frame fusion beats the single-frame prefilter by about 2.5 points. Below that, a single-frame denoise does as well.
- **Assessment:**
  - Multi-frame fusion adds a little at high intensity, but needs optical flow inside ReShade (several pyramid passes per frame). It carries ghosting risk that this test does not measure, and it adds nothing on temporal-upscaler output at moderate intensity.
  - Not taken to Tier 2. The denoise-then-sharpen structure is screened on all sets as B1 (below).
- **Shader-feasible alignment** (`MODE global`, `claude_p17m_m1g_qrisp.{json,log}`; N 2, τ 0.015):
  - One phase-correlation translation per frame, which a cheap low-resolution pass could estimate, instead of dense flow.
  - Result: +0.8 / +1.7 / +3.6% at g_mid 1.0 / 1.15 / 1.25, worse on 16 of 18 cells.
  - QRISP's camera motion has rotation and parallax, so M1's gain requires dense flow. That closes the lead for a colour-only ReShade effect.

### B1: edge-preserving prefilter, then P16 (all eight sets; `set_b1`, `claude_p17m_b1_<set>.json`, `claude_p17y_evidence_b1.json`)

- **Method:** a 5×5 bilateral filter (spatial σ 1; range τ 0.01 / 0.015 / 0.02 on perceptual luma; RGB shares the weights), then P16.
- **Result (best τ 0.01; relative LPIPS vs P16 at the four targets):**
  - QRISP −0.5 / +3.4 / +0.7 / +2.5
  - NSS +5.0 to +9.3
  - val +1.3 to +1.8
  - dev +3.2 to +3.6
  - FH6 +0.4 to +2.0
  - BSDS +1.4 to +1.7
  - splats +4.6 to +7.8
  - SRGD +4.0 to +12.6
  - Larger τ is worse everywhere.
- **Conflict with the M1 control:** that control found −1.4% at g_mid 1.15 on QRISP. It used OpenCV's colour-distance bilateral and matched intensity with its own per-family grid, so it is not the standard pipeline; the standard read-out decides. **Rejected:** the prefilter removes texture that P16 would otherwise restore.

### M2: Acuity's shipping temporal history on real sequences (`_p17m_temporal.py`, `claude_p17m_m2_qrisp.{json,log}`)

- **Method:** `candidate_ref.sequence` (`ACUITY_TEMPORAL=1`) runs over the 8 previous QRISP frames plus the current one at 60 fps. It is compared with P16 spatial at matched g_mid.
- **Result:** mean −0.01 to +0.04% (per family −0.36 to +0.45%), and detail RMSE +0.000 to +0.012.
  - As designed, the history neither helps nor hurts single-frame quality. Its purpose is stability, and these test frames have camera motion, so static matching rarely holds.

### Cycle conclusion (development cycle on QRISP, continued)

Since QRISP, the cycle has tested:
- region selection (Y4/P17j);
- a non-linear edge-profile method (E1);
- multi-frame fusion with input-estimated flow (M1);
- denoise-then-sharpen (B1);
- the shipping temporal path (M2).

Only M1 shows a gain beyond P16: about −1.2% LPIPS on QRISP at g_mid 1.25, from aliasing and noise suppression, not from recovered detail. It needs in-shader optical flow, and its ghosting risk is unmeasured. **P16 retained.**

### DZ1: depth-gated strength (new input; Tier 1 on Arm Bistro, the only set with engine depth; `_p17d_depth.py`, `claude_p17d_dz1.{json,log}`)

- **Method:** ReShade can expose the depth buffer.
  - Depth edges come from log view depth, as the largest 5×5 difference / 0.1, which marks silhouettes and their halo reach (6.5–6.9% of pixels).
  - Output = x + (1 − a·E)·(P16 − x), with a = 0.5 or 1 (less at silhouettes) and −0.5 (more there), matched to g_mid.
- **Result (relative LPIPS vs P16 at g_mid 1.15 / 1.25):**

| Variant | NSS output | TAAU output |
|---|---|---|
| a 0.5 | +1.9 / +6.1 | −1.3 / +0.3 |
| a 1 | +7.5 / +7.0 | −0.5 / +5.2 |
| a −0.5 | −0.2 / −5.4 | +2.6 / +2.0 |

- **Reading:** the sign flips between two upscalers on the same scene and frames. Whether silhouettes need less or more sharpening depends on the upscaler, not on depth, so no fixed depth rule exists. One scene also cannot validate a depth method.
- **Rejected.** Depth access in ReShade is also often unavailable or needs per-game setup.

### A1: matched-artifact read-out (`_p17y_artifact_matched.py`; `claude_p17y_artifact_{j1,sl,sp,f2}.json`; existing results, no new renders)

- **Question:** the goal's other criterion, "stronger useful sharpening at equivalent artifact levels".
  - Per clip, the artifact budget is P16's overshoot (`oor`) or high-band gain (`g_hf`) at its own g_mid 1.15 / 1.25.
  - Each candidate's g_mid and LPIPS are read at the same artifact value. This was run on all eight sets for D7, P17j, SL, SP and F2.
- **More intensity at equal artifact:** none.
  - D7 / P17j g_mid change: −0.9 to +0.9%.
  - SL: −2.4 to +1.4%. SP: −1.4 to +3.7%, positive only at equal g_hf, where its LPIPS is worse (up to +2.1%).
  - F2: −1.8 to +1.3%.
- **LPIPS at equal artifact:**
  - P17j: QRISP −0.3 to −0.5%, NSS −0.5 to +0.2%, val/dev/FH6 −1.1 to −3.6%, BSDS −0.5 to −1.8%.
  - SL at equal overshoot: −1.6 to −8.7% on NSS/val/dev/FH6/BSDS.
- **Confound:** these candidates reach the artifact budget at *lower* g_mid, and LPIPS rises steeply with intensity (val P16: +3.8% g_mid ≈ +16% LPIPS). The LPIPS gains at equal artifact are therefore mostly lower intensity, not better quality.
- **Conclusion:** none of the screened candidates gives stronger sharpening for the same overshoot or noise amplification. On this axis too, P16 sits on the frontier.

### L1: learned non-linear band term, two-fold cross-set validation (`_p17l_learn.py`, set `l1`; written before any L1 result)

- **Method:** inside P16, the band term becomes band + net(band), where net = conv3×3(1→8) → ReLU → conv3×3(8→1).
  - That is 153 weights with a 5×5 receptive field on the band map. The last layer starts at zero, so training starts at P16.
  - Loss as in NG1: LPIPS + 2·(g_mid − 1.2)² at Strength 1.2, random 384² crops, the sets weighted equally, 600 Adam steps.
- **Overfitting control:**
  - Fold A trains on dev, FH6 dev, QRISP and BSDS. Fold B trains on val, NSS, splats and SRGD.
  - Each model is scored only on the four sets it never saw (`claude_p17l_l1_<set>.json`), at matched intensity vs P16 (`_p17y_evidence.py`).
- **Rule for Tier 2 (fixed now):**
  - held-out mean ≤ −0.5% at g_mid 1.15 and 1.25, and ≤ 0 at g_grad 1.15 and 1.25, on at least 5 of the 6 non-trivial held-out sets (QRISP, NSS, val, dev, FH6, BSDS);
  - no held-out set mean above +1.0% at any target.
**Result** (held-out only; `claude_p17l_l1_<set>.{json,log}`, `claude_p17y_evidence_l1.json`, weights `claude_p17l_l1_{A,B}.pt`). Relative LPIPS vs P16 at g_mid 1.15 / 1.25 / g_grad 1.15 / 1.25:
- QRISP +0.9 / +3.7 / +0.5 / +3.6
- NSS +0.2 / +4.9 / +0.1 / +1.7
- val −0.3 / +5.2 / −0.6 / +3.0
- dev +6.9 / +5.8 / +2.7 / +7.8
- FH6 +0.4 / +2.2 / +0.6 / +2.7
- BSDS +17.2 / +17.0 / +21.2 / +20.0
- splats and SRGD 0.0

**Verdict:** fails the rule on every set; rejected.
- The training loss was noisy, and what it learned on four sets does not transfer to the other four.
- A non-linear band term trained by LPIPS overfits the data it is trained on. This is the overfitting risk the two-fold design was there to expose.

### Fresh-data search, second pass (2026-12-02; nothing downloaded)

Still no public set pairs current DLSS/FSR/XeSS output with a reference beyond those already used.
- **GameIR** (huggingface.co/datasets/LLLebin/GameIR, MIT; CARLA/Unreal):
  - 960×720 / 1920×1440 SR pairs; the card does not say whether LR is rendered natively. Depth and segmentation are included; no motion vectors.
  - Mini SR subset 11.3 GB (4 tar shards of 2.3–3 GB); full SR 114 GB.
  - An Acuity input would have to be a spatial upscale made here, like SRGD, where every P17 candidate was neutral. Its power to separate candidates is likely low.
- **SRVG** (Hugging Face, `ericphann/video-game-super-resolution`): 270p / 1080p Unreal pairs, single images (4×; too coarse for a post-upscaler sharpener).
- **FSR 4 upscaler comparison** (`zgauthier2000/fsr4-shader-performance-overrides`): synthetic scenes; the frames are not published.
- **CIDER** (two AAA games, G-buffers) and a 120 Hz game-engine set: described in 2026 preprints; release not stated.

### Pre-registered GameIR check (written 2026-12-02 before any GameIR file was downloaded; runs only if the owner approves the download)

- **Data:**
  - One GameIR mini SR shard (about 3 GB, huggingface.co/datasets/LLLebin/GameIR, MIT), stored under `bench/ext/gameir/` (ignored).
  - The low-resolution 960×720 frame is upscaled 2× to 1920×1440 with Lanczos-3 in linear light, then 8-bit sRGB. This is a spatial-upscaler stand-in made here, since GameIR has no upscaler output.
  - The reference is the 1920×1440 frame.
  - Tiles: three 512² tiles per frame at fixed positions. Up to 48 frames, spread evenly over the shard's sorted sample keys.
  - Acceptance as `fh6_data`: shift ≤ 1 px and low-pass RMSE ≤ 6 codes. At least 60 accepted tiles are needed, otherwise the run is void.
- **Candidates (frozen now):** P16 vs P17j a, D7 local and SL r1.0, with USM as a reference only.
- **Read-outs:**
  - `_p17y_evidence.py` at matched g_mid / g_grad 1.15 and 1.25;
  - `_p17y_artifact_matched.py` at matched oor / g_hf.
- **Criterion (one run):**
  - A candidate counts as better on GameIR if its mean relative LPIPS is ≤ −1.0% at both g_mid targets and ≤ −0.5% at both g_grad targets, with no target above +0.5% and detail RMSE no worse than +0.1 codes.
  - It is promoted only if, in addition, the totality of evidence (all eight earlier sets) shows no set mean above +1.0% at any target. P17j a currently meets that limit, but only just (worst set means: NSS +0.8%, BSDS +0.7%). Its cost (about 2× P16 at 4K) still has to be judged acceptable.
  - Any candidate that passes still goes through Tier 2 and Tier 3: shader build, parity, compile matrix, warnings, RTI/RGA, GPU timing, and the HUD/probe/temporal checks.

### GameIR check: result (run once, 2026-12-02)

- **Data as run:** the owner approved the download. The mini **test** SR shard (`mini_dataset/test/GameIR-SR/GameIR-SR-000000.tar`, 1.49 GB, smaller than the "about 3 GB" estimate) was read directly from the tar (`bench/gameir_data.py`, never extracted). CARLA Town05, two scenes (`static_town05`, `dynamic_town05`), 20 sequences × 6 frames each. Details fixed when writing the loader, before any method was run: families = scene; tiles at x 192 / 704 / 1216, y 464 (vertically centred in 1440p).
- **Acceptance:** 109 of 144 tiles (dynamic 54/72, static 55/72; low-pass RMSE median 5.26 codes, |shift| ≤ 0.66 px). The run is valid (≥ 60).
- **Relative LPIPS vs P16** (`claude_p17g_evidence_gameir.json`; g_mid 1.15 / 1.25, g_grad 1.15 / 1.25):

  | Candidate | g_mid 1.15 | g_mid 1.25 | g_grad 1.15 | g_grad 1.25 | detail RMSE |
  |---|---|---|---|---|---|
  | P17j a | −0.1% | −0.2% | −0.2% | −0.3% | −0.002 to −0.006 |
  | D7 local | −0.1% | −0.3% | −0.2% | −0.3% | −0.002 to −0.006 |
  | SL r1.0 | +0.0% | +0.0% | +0.0% | +0.0% | ≈ 0 |
  | USM (reference) | +12.4% | +18.1% | +13.2% | +19.0% | — |

  Both families have the same sign for every candidate.
- **Matched artifact** (`claude_p17g_artifact_gameir.json`): at P16's oor or g_hf, every candidate's g_mid is within ±0.1% of P16's, and LPIPS is −0.3 to +0.0%.
- **Context:** P16 at S1.2 lowers LPIPS vs the unsharpened Lanczos input by about 18% (0.194 → 0.158 dynamic, 0.183 → 0.151 static).
- **Verdict:** no candidate meets the criterion (≤ −1.0% at both g_mid targets). D7 and P17j are consistently slightly better, but by 0.1–0.3%, which is well inside what the criterion was written to exclude, and they cost about 2× P16. **P16 retained.** GameIR is now spent and counts as development data.


## Cycle T/AB (new goal, 2026-12-02): processing domain and per-pixel band scale

Pre-registered before any run. Both are new axes for this project (search of the research log: no earlier domain or per-pixel band-scale experiment).

- **T1, transfer domain.** P16 computes and applies its correction on SDR code values (gamma-encoded). T1 runs P16 unchanged on x^γ and maps back with ^(1/γ), so the correction is estimated and limited in another domain: γ 0.75 (darker tones compressed), 1.5, 2.2 (≈ linear light). This changes where halos fall (bright vs dark side of an edge) and how strong shadow vs highlight detail is treated.
- **AB1, per-pixel band scale from a local blur estimate (adaptive deconvolution).** The band kernel's q (blur width of P16's 5×5 band) becomes per pixel. Local edge blur σ_b from the gradient ratio (Zhuo–Sim): r = |∇y| / |∇(G₁ ∗ y)|, σ_b = 1/√(r² − 1), clamped to [0.3, 3]; averaged over 5×5 with |∇y|² weights. q = 0.1 … 0.35, ramped between the 25th and 75th percentile of σ̂ on `dev` edges (fixed once from `dev`, then frozen). Two directions: **AB1+** (blurrier → coarser band) and **AB1−** (blurrier → finer band).
- **IT1, cascaded limited sharpening (Van Cittert-style iteration).** P16 applied k times at the same Strength (k = 2, 3). Each pass re-estimates gate, regional strength and limiter on the already-sharpened image, so each step is limited to the current local range: edges can steepen further without leaving the range. Cost k × P16. Added before any T1/AB1 result was read.
- **Screen:** sets `t1`, `ab1`, `it1` on the nine development sets (`qrisp_test arm_nss val dev fh6_dev bsds_val splat_dev srgd_test gameir_test`), `_p17y_evidence.py` and `_p17y_artifact_matched.py`.
- **Advance rule:** mean over the nine set means ≤ −1.0% at both g_mid targets and ≤ −0.5% at both g_grad targets, with no set mean above +1.0% at any target and no increase in oor at matched g_mid.
- **Confirmation for any candidate that advances:** one run on an unseen GameIR train shard (other CARLA towns; downloaded only then), same loader and criterion as the GameIR check; then Tier 2/3.

### Cycle T/AB/IT: results (screen run once on the nine sets)

Relative LPIPS vs P16, set means at g_mid 1.15 / 1.25 (`claude_p17t_evidence_{t1,ab1,it1}.json`, `claude_p17t_artifact_it1.json`; per-set files `claude_p17t_<set>_<split>.json`). AB1 ramp from `dev`: σ̂ 0.757 → 1.226 (`claude_p17ab_calib.json`).

- **T1 (domain):** γ 0.75 about neutral (−0.7 to +0.7% on every set). γ 1.5 and 2.2 (toward linear light) worse on 7–8 of 9 sets (up to +21% on NSS); only FH6 improves (−0.5 to −1.2%). Gamma-encoded code values remain the better working domain. **Rejected.**
- **AB1 (per-pixel band scale):** AB1+ worse (BSDS +6%, dev +6%). AB1− wins only on already-sharp content (bsds_sharp −21.8%, ALSaRR shading −12.7%, both families where any sharpening hurts) and on XeSS val (−0.7 / −1.8%). It is worse on temporal-upscaler output (NSS +1.3%, FH6 +1.4%, QRISP up to +2.4% per family), and neutral on splats, SRGD and GameIR (the band slot is mostly inactive there). **Rejected.**
- **IT1 (cascaded P16):** IT2 / IT3 are better on NSS (−6.0 / −8.0% at g_mid 1.25), GameIR (−0.5 / −2.8%), FH6 and val. They are worse on QRISP (+2.8 / +4.0%), splats (+2.7 / +1.6%) and SRGD (+3.9 / +4.5%). At matched artifact level, g_mid is −3.9 to +1.6% at P16's oor, and LPIPS at P16's g_hf is +1 to +13% on most sets. The cascade steepens edges but also amplifies high-band noise and aliasing faster. **Rejected.**
- **Pattern (again):** every change that helps one upscaler family hurts another. The upscaler-dependent optimum, not a missing filter, is what limits single-frame methods here (W20).

### IS1: per-frame choice between P16 and the cascade (pre-registered before computing any feature)

- **Hypothesis (from IT1):** the cascade helps where the input carries little high-band energy (NSS, GameIR) and hurts where aliasing or noise is high (QRISP DLSS/FSR 1, splats, SRGD). A whole-frame input statistic can then choose IT2 or P16 per frame; a shader can compute it in its existing regional pass.
- **Features (input only, mean over the family's tiles):** h = high-band / mid-band amplitude ratio of luma, √(P(0.40–0.50 c/px) / P(0.10–0.30)); and P16's own regional softness m (mean of `cr.regional(x, 1)[0]`).
- **Selector:** IT2 if feature < threshold (for h) or > threshold (for m), else P16. Per family, the outcome is IT2's relative LPIPS if chosen, 0 otherwise.
- **Honest estimate: leave one set out.** For each of the nine sets, the threshold (and which feature) is chosen on the other eight sets (maximizing mean improvement over the four targets, set means weighted equally) and applied to the held-out set.
- **Advance rule:** the held-out results must meet the screen rule (mean ≤ −1.0% at both g_mid targets, ≤ −0.5% at both g_grad targets, no set mean above +1.0%). If it advances: confirmation on an unseen GameIR train shard, then Tier 2/3.

**IS1 result (`claude_p17is_select.json`, features `claude_p17is_features.json`): rejected.** The hypothesis does not hold. NSS has a high h (0.173) yet gains from the cascade; splats have a low h (0.056–0.062) yet lose. Regional m does not separate them either. Three families cannot reach every target with IT2 and are left out (ALSaRR at 1.15; SRGD Subway and Realistic). Leave one set out, the selector picks P16 on almost every held-out set. Its mean is +0.14 / +0.28% (g_mid 1.15 / 1.25) and +0.03 / +0.25% (g_grad), and splats are worst at +3.0%. No input statistic tested predicts where the cascade helps.

### IT2e: edge-gated cascade (pre-registered before any IT2e run)

- **Hypothesis (from IT1's matched-artifact read-out):** the cascade's gains come from steepening edges a second time; its losses come from re-amplifying texture, noise and aliasing (g_hf grows faster than P16's). A second pass applied only on coherent edges should keep the first and drop the second.
- **Method:** y₁ = P16_S(x); y₂ = y₁ + w · (P16_S(y₁) − y₁), with w from the D10 local structure tensor of y₁'s perceptual luma: w = c^p · e / (e + τ), where c is the tensor coherence² (as `structure_local`), e = Jxx + Jyy (Sobel energy) and τ = 0.004 (half weight at a step of about 4 codes). Variants: **IT2e p2** (p = 2) and **IT2e p1** (p = 1). Cost about 2 × P16.
- **Screen and advance rule:** as cycle T/AB/IT (nine sets, same rule), plus no increase of g_hf at matched g_mid on any set mean beyond +2%.
- **Confirmation if it advances (once):** unseen GameIR mini train shard `GameIR-SR-000000.tar` (other CARLA towns; downloaded only then), same loader rules, same criterion as the GameIR check; then Tier 2/3.

**IT2e result (`claude_p17t_evidence_it2e.json`, `claude_p17t_artifact_it2e.json`): rejected; hypothesis falsified.** Gating the second pass to coherent edges removes most of the NSS gain: p2 gives +4.2 / −1.6% (g_mid 1.15 / 1.25) against IT2's +3.3 / −6.0%. The losses stay: QRISP +2.6%, splats +4 to +5%, SRGD up to +8.8%, BSDS up to +6.1%. GameIR and FH6 improve (−0.7 to −5.0%). The cascade's NSS gain therefore does not come from re-steepening edges.

## Cycle PS: strength-ramped D8 (P17s), pre-registered before any run (2026-12-02)

- **Evidence that motivates it (all recorded earlier):** on data never used to tune it, P17h's advantage over P16 grows with intensity: NSS +0.7 → −7.2%, GameIR +0.2 → −1.0%, QRISP +0.8 → 0.0% (g_mid 1.15 → 1.25). On best-achievable LPIPS (each method at its own best Strength; `_p17o_best.py`, `_p17o_bestfit.py`) P17f is better than P16 on 8 of 9 sets (mean −1.9%). The S1 component split puts the loss at light intensity on D8, the tangent-smoothed pixel-scale detail term: QRISP D8 +1.1% at 1.15, D7 −0.4%.
- **Mechanism:** tangent smoothing of the pixel-scale term removes a little genuine fine detail, which matters most when the correction is small, and suppresses the noise and aliasing that the term amplifies, which grow with Strength.
- **P17s:** P17h with D8's blend weight multiplied by r(S) = clamp((S − s0) / (s1 − s0), 0, 1). Variants (s0, s1): **a** (0.8, 1.6), **b** (1.2, 2.0), **c** (1.6, 2.4). D7, the softness fade and everything else are unchanged.
- **Selection (development data, nine sets):** among a/b/c, the variant with the lowest worst-set mean over the four targets; ties go to the lower mean. Advance rule for the selected one: mean ≤ −1.0% at both g_mid targets and ≤ −0.5% at both g_grad targets; no set mean above +1.0%.
- **Independent validation (frozen variant, run once; data not yet obtained):**
  - **QRISP training scenes** (10 Unity scenes never used here; DLSS/FSR exist only for the test scenes, so the temporal-upscaler output is produced here): `arm_data`'s TAAU, fixed before this cycle, run on the jittered −1 mip-biased 540p colour with motion vectors and jitter offsets, against the Enhanced 1080p reference. Frames ≥ 20 of each 30-frame segment; tiles and acceptance as `srgd_data` / `fh6_data`; families = scene.
  - **GameIR mini train shard** (other CARLA towns), loader as `gameir_data`.
  - **Criterion on the union of these new sets:** mean ≤ −1.0% at g_mid 1.25 and ≤ −0.5% at g_grad 1.25; mean ≤ +0.3% at g_mid / g_grad 1.15; no new family above +1.5% at any target; detail RMSE ≤ +0.1; g_hf ≤ +2%; oor ≤ +5% at matched g_mid.
  - Then Tier 2/3 (shader, parity, compile, warnings, RTI/RGA, timing, HUD/probes/temporal).

### Cycle PS: screen result and the fresh-validation candidate (recorded before any fresh frame was scored)

Nine development sets (`claude_p17ps_ps_<split>.json`, `claude_p17ps_evidence.json`). Means over the nine set means at g_mid 1.15 / 1.25, g_grad 1.15 / 1.25 (worst set per target):

| Candidate | Means | Worst set per target | Worst set (mean of 4 targets) |
|---|---|---|---|
| P17h | −1.19 / −2.76 / −1.13 / −2.22 | +0.84 / +0.23 / +0.37 / +0.37 | +0.26 |
| P17s a | −0.91 / −2.57 / −0.82 / −2.04 | +0.03 / +0.19 / +0.03 / +0.37 | +0.15 |
| P17s b | −0.83 / −1.93 / −0.80 / −1.58 | +0.28 / +0.07 / +0.21 / +0.15 | +0.05 |
| P17s c | −0.83 / −1.46 / −0.80 / −1.40 | +0.28 / −0.00 / +0.21 / +0.05 | −0.00 |

- The ramp works as intended where it was aimed: QRISP +0.8% → −0.3 / −0.4% and NSS +0.8% → 0.0 / +0.3% at g_mid 1.15, with NSS keeping −5.7% at 1.25. It costs gains on splats, dev and val at 1.25.
- **Selection rule** → P17s c. **Advance rule: P17s c fails** (−0.83% at g_mid 1.15 against ≤ −1.0%); a and b fail the same way. Cycle PS therefore produces no advancing variant.
- **P17h passes the same advance rule** on the nine sets (all means ≤ −1.1%, no set above +1.0%).
- **Decision recorded before any fresh frame is scored:** the fresh validation (QRISP training scenes through the fixed TAAU, plus the GameIR mini train shard, Town01–04, acceptance 110/144 tiles) has **P17h as its only promotable candidate**, under the fresh criterion written above. P17s c is run alongside for information only and cannot be promoted from this run.

### QRISP training scenes: data conventions (measured from the inputs, recorded before any sharpener was scored on them)

- **Scenes:** the three training archives the owner downloaded (ScifiFacility 21, FloodedGrounds 21, CBApocalypse 30 segments of 30 frames). Only `540p/{MipBiasMinus1Jittered, MipBiasMinus1, MotionVectorsMipBiasMinus1, CameraData}` and `1080p/Enhanced` were extracted to `bench/ext/qrisp/QRISP/`. Ten training scenes were planned; three were obtained (archive size).
- **EXR reading:** the installed OpenCV has no OpenEXR support and a package install was not available, so `qrisp_train_data._exr` reads the motion-vector files directly (HALF channels, ZIP compression, per the public OpenEXR layout). Checked: A = 1, B = 0, R/G smooth and finite.
- **Motion vectors** (`calib`, frame 10 warped onto 11 on 6 segments per scene, 24 conventions): all three scenes choose **R = horizontal, G = vertical, vertical negated (Y-up), scale 1** (screen fraction). The pre-registration assumed R = vertical; the channel assignment was therefore added to the measured conventions. The warp reduces the frame-to-frame error 3.5× / 2.3× / 2.4× (0.033 vs 0.115, 0.029 vs 0.066, 0.021 vs 0.051). The first calibration's no-warp baseline compared the wrong frames (jittered vs unjittered of the same frame); fixed.
- **Jitter:** shift of the jittered render relative to the unjittered one vs the stored offset (Halton, ±0.5). Sign: x negative, y positive on all scenes. Magnitude: phase correlation 0.56–0.65 (x) / 0.49–0.53 (y), a 0.1 px bicubic grid search on a subset 0.37–0.64 / 0.25–0.51 (noisier); together they bracket 0.5, which is what offsets in output-resolution (1080p) pixels give at the 2× ratio. **Used: kx = −0.5, ky = +0.5** for all scenes (estimates kept in `claude_p17fr_qrisp_train_calib.json`).
- These choices use the low-resolution inputs only (no reference, no sharpener) and are identical for every method scored.

### Cycle PS: fresh validation result (run once, 2026-12-03) — P17h fails, P16 retained

QRISP training scenes through the fixed TAAU (63/108 tiles accepted: ScifiFacility 18, FloodedGrounds 18, CBApocalypse 27; low-pass RMSE medians 6.4 / 6.0 / 4.5) and the GameIR mini train shard (4 families). Files: `claude_p17fr_fr_{qrisp_train,gameir_train}.json`, `claude_p17fr_criterion.json` (`_p17fr_criterion.py`; "mean" checked both as mean of set means and as family-pooled mean, both must pass), `claude_p17fr_evidence.json`, `claude_p17fr_artifact.json`.

Relative LPIPS vs P16 at matched g_mid 1.15 / 1.25, g_grad 1.15 / 1.25 (set means):

| Set | P17h | P17s c |
|---|---|---|
| QRISP train | +1.4 / +1.1 / +0.8 / +0.1 (3 of 12 family-targets > +1.5%) | −0.3 / −0.4 / −0.3 / −0.7 |
| GameIR train | +0.3 / −0.3 / +0.1 / −0.6 | −0.1 / −0.2 / −0.1 / −0.2 |
| **Union (set-mean)** | **+0.87 / +0.40 / +0.46 / −0.26**; worst family +2.33 (CBApocalypse) | **−0.21 / −0.31 / −0.19 / −0.48**; worst family +0.07 |

- **P17h fails the pre-registered criterion** on every LPIPS rule (needs ≤ −1.0 / ≤ −0.5 at 1.25, ≤ +0.3 at 1.15, no family > +1.5). Artefact and detail rules pass (detail −0.07, g_hf −3.1%, oor −0.9%). **P16 stays production.**
- **P17s c** (information only; not promotable from this run) is better than P16 on all 7 fresh families within +0.07% and artefact-neutral, but its gain (−0.2 to −0.5%) is far below the −1.0% bar.
- Matched-artefact read-out: at P16's oor / g_hf budget P17h delivers +0.3 to +1.5% more g_mid at −0.0 to −0.7% LPIPS; P17s c ±0.5% g_mid at −0.1 to −0.9% LPIPS. Neither is a meaningful margin.
- **Reading:** P17h's advantage on the development sets (−1.1 to −2.8% means) does not transfer to temporally reconstructed game frames. Its loss is largest at light intensity and on the scene with the most fine, aliased geometry (CBApocalypse), consistent with the cycle-PS mechanism (D8 amplifies reconstruction aliasing). The development-set gains were partly set-specific; all P17 candidates are now closed at this quality level.

## Cycle LL: robust (local-Laplacian-style) band term, pre-registered before any run (2026-12-03)

- **Motivation:** every P17 candidate re-allocated gain spatially or directionally, and none transferred to fresh data; the fresh failures concentrate on aliased geometry (CBApocalypse, DLSS families), where large neighbour differences dominate the band term. Local Laplacian filters (Paris, Hasinoff & Kautz 2011; Aubry et al. 2014) allocate detail gain by the **amplitude** of each neighbour difference instead: small differences (texture) are enhanced, large ones (edges, stair-steps) are passed or compressed, without halos. Nothing in this project has done that per tap (H24 tapered the whole band term by the local range and was rejected).
- **Form:** P16's band high-pass is c − Σ w_q y_q = Σ w_q (c − y_q) with the shipping 5×5 weights (q = 0.2). LL replaces it by Σ w_q ψ(c − y_q) inside P16 (`BAND_HP` hook; gate, coring, Nyquist protection and limiter unchanged). One 25-tap loop with a cheap ψ: shader-feasible in the existing pass.
- **Variants:** **LLt σ** with ψ(d) = σ·tanh(d/σ), σ ∈ {0.03, 0.06, 0.12} (perceptual luma); **LLb** ψ(d) = d·(1 + exp(−d²/(2·0.03²))) (small differences doubled, edges linear: the LLF detail-boost shape); **LLt 0.06 +d** = LLt 0.06 with the pixel-scale detail term also multiplied by ρ = min(1, |Σ w ψ| / |Σ w d|) so soft regions are covered too.
- **Data:** the nine development sets plus the two sets spent by cycle PS (qrisp_train, gameir_train): 11 sets, all development data. No fresh set exists, so any promotion would rest on the totality of evidence (owner rule) after Tier 2/3.
- **Selection:** the variant with the lowest worst-set mean over the four targets (ties → lower mean).
- **Advance rule (to Tier 2):** mean of the 11 set means ≤ −1.0% at both g_mid targets and ≤ −0.5% at both g_grad targets; no set mean above +0.5% at any target; leave-one-set-out (select by the same rule on 10 sets, score the 11th) mean ≤ −0.5% at g_mid 1.25; mean detail RMSE change ≤ +0.1, g_hf ≤ +2%, oor ≤ +5% at matched g_mid.

### Cycle LL: result (screen run once on the 11 sets) — rejected

`claude_p17ll_ll_<split>.json`, `claude_p17ll_rule.json` (`_p17_cycle_rule.py`; arm_nss drops out because the strongly saturating variants never reach the targets there). Means of set means at g_mid 1.15 / 1.25, g_grad 1.15 / 1.25:

| Variant | Means | Notes |
|---|---|---|
| LLt 0.03 | +4.2 / +3.2 / +2.7 / +1.8 | BSDS val +12%, val +8.5%; QRISP test / train −1.1%; g_mid 1.25 unreachable on FH6 |
| LLt 0.06 | +2.1 / +3.3 / +1.3 / +2.6 | FH6 +7.4%, BSDS +9.7%; QRISP −0.5 / −0.7% |
| LLt 0.12 | +1.2 / +2.0 / +0.4 / +1.3 | QRISP −0.3 / −0.4% |
| LLb | +0.4 / +0.5 / +0.2 / +0.4 | FH6 +2.2%; selected by the rule |
| LLt 0.06 +d | +3.8 / +2.5 / +4.0 / +7.1 | QRISP train −3.7%, splats +9% |

- **Fails every LPIPS rule** (selected LLb: LOSO +0.45%). Detail RMSE, g_hf and oor also worsen for the saturating variants (they need more Strength to reach the same g).
- **Reading:** per-tap saturation of large differences removes edge contrast, which LPIPS rewards on every set except the aliased temporal-upscaler sets, where it suppresses stair-step amplification (the same split seen in IT1, AB1 and P17h). Amplitude-domain allocation does not escape the trade-off; it is another axis along which the optimum is content-specific (W20).

## Cycle CH: chroma detail term on top of P16, pre-registered before any run (2026-12-03)

- **Motivation:** P16 adds one luma shift to R, G and B, so colour differences (R−Y, B−Y) are never sharpened. H20 showed that USM's lead on two test clips was not chroma-driven; chroma detail added *to* P16 has never been screened. The intensity measures (g_mid, g_grad) are luma-based, so at matched intensity any LPIPS change is the chroma term's own effect.
- **CH λ:** after P16, C_k = R/G/B − Y (Y = the code-value luma P16 uses); add λ·S·(C_k − blur5(C_k)) with the shipping band kernel (q 0.2), limited to C_k's own 3×3 range, then clamp to [0, 1]. λ ∈ {0.1, 0.25, 0.5}.
- **Data, selection, advance rule:** as cycle LL (11 sets, `_p17_cycle_rule.py`).

### Cycle CH: result (screen run once on the 11 sets) — rejected

`claude_p17ch_ch_<split>.json`, `claude_p17ch_rule.json`. Means of set means (g_mid 1.15 / 1.25, g_grad 1.15 / 1.25): CH 0.1 −0.03 / −0.09 / −0.05 / −0.10; CH 0.25 −0.07 / −0.19 / −0.11 / −0.21; CH 0.5 −0.12 / −0.27 / −0.17 / −0.31 (worst set +0.21). Artefact-neutral (detail −0.002, g_hf −0.1%, oor 0). The gain is concentrated on spatial upscales (SRGD −1.75%, BSDS val −0.73% at λ 0.5); temporal-upscaler sets are ±0.2%. Fails the advance rule (selected CH 0.1, LOSO −0.09%). Chroma detail is real but small: about a tenth of the bar.

**Context for the next cycle (existing files, no new run):** P17s c on all 11 sets (`claude_p17ps_ps_*`, `claude_p17fr_fr_*`) is −0.71 / −1.25 / −0.69 / −1.23%, worst set +0.28%, LOSO −1.25%; it fails only g_mid 1.15 ≤ −1.0, where its D8 ramp is off and only D7 acts. Gains at light intensity are the binding constraint for every candidate so far.

## Cycle CB: combining the light-intensity-safe components, pre-registered before any run (2026-12-03)

- **Evidence (existing files, ranked at g_mid 1.15 over ≥ 8 sets, `$TEMP/rank115.py` logic):** every robust light-intensity gain comes from D7 (D7 local −0.88 to −0.91%, worst set +0.28%; P17s a −0.91%, worst +0.03% on 9 sets, −2.57% at 1.25). Independent mechanisms with their own small robust gains: E1 cap 1.25 (capped shock-filter edge step) −0.48%, worst +0.35%; CH 0.5 −0.12%, worst +0.18%. They were never combined. Gains at 1.15 are the binding constraint (cycles PS, LL, CH).
- **Candidates:** band term = D7 (local, cap 1.25) + λ·w·(d_shock − band), where w·(d_shock − band) is E1 cap 1.25's change to the band term (coherence² weight); D8 soft with P17h's softness fade and a Strength ramp; then CH 0.5 after the pass.
  - **CB a:** P17s a ramp (0.8–1.6), λ 0, + CH 0.5
  - **CB b:** P17s a ramp, λ 0.5, + CH 0.5
  - **CB c:** P17s a ramp, λ 1.0, + CH 0.5
  - **CB d:** P17s c ramp (1.6–2.4), λ 1.0, + CH 0.5
- **Data, selection, advance rule:** as cycle LL (11 sets; `_p17_cycle_rule.py`). Caveat recorded now: these components were each screened on these sets, so a pass is Tier-2 eligibility only; promotion additionally needs a data set never scored by any P17 candidate.

**Fresh-data search (2026-12-03):** Arm's neural-graphics dataset holds only the Bistro scene for NSS (already scored). RDG (Zheng et al., CVPR 2025; ModelScope `Sunny21/RDG_Dataset`, CC-BY-NC-4.0, 492 GB; test split 29.9 GB HR + 2.34 GB ×4 LR; Cycles renders with normals, BRDF, depth and motion vectors) is a ×4 spatial task without jitter: its upscaled output reads very soft, where P17-family terms fade out (SRGD / GameIR showed near-zero differences there), so it would not discriminate; not downloaded. The remaining unscored temporal-upscaler source is the other 7 QRISP training scenes (licence-gated; owner download).

### Cycle CB: result (screen run once on the 11 sets) — no variant advances

`claude_p17cb_cb_<split>.json`, `claude_p17cb_rule.json`. Means of set means (g_mid 1.15 / 1.25, g_grad 1.15 / 1.25), worst set per target:

| Variant | Means | Worst set | detail / g_hf / oor |
|---|---|---|---|
| CB a (ramp a, λ 0) | −0.87 / −2.29 / −0.86 / −2.01 | +0.25 / +1.05 / +0.10 / +0.04 | −0.05 / −0.6% / +0.4% |
| **CB b (ramp a, λ 0.5)** | **−1.05 / −2.41 / −0.91 / −1.91** | +0.31 / **+1.08** / +0.17 / +0.00 | −0.04 / −0.3% / −0.9% |
| CB c (ramp a, λ 1.0) | −0.98 / −2.01 / −0.67 / −1.55 | +0.53 / +1.03 / +1.87 / +0.64 | +0.05 / +1.1% / −1.5% |
| CB d (ramp c, λ 1.0) | −0.92 / −1.24 / −0.66 / −1.02 | +0.72 / +0.13 / +1.97 / +1.54 | +0.07 / +1.5% / −0.2% |

- Selected **CB b**: passes every mean rule, LOSO (−2.17%) and the artefact rules; **fails "no set above +0.5%" only on qrisp_train at g_mid 1.25 (+1.08%)**. Not advanced.
- Half the shock step (λ 0.5) adds to D7 at light intensity (CB a → b: −0.87 → −1.05% at 1.15); the full step hurts BSDS and g_grad.
- **Diagnosis (input statistic only):** regional softness m, 10/50/90th percentiles: qrisp_train 0.82 / 1.18 / 1.46 (this project's TAAU is soft), gameir_train 0.59 / 1.33 / 1.54, qrisp_test 0.50 / 0.72 / 1.02, arm_nss 0.72 / 0.92 / 1.24, fh6_dev / val / dev ≤ 0.92 at p90 except val. D8's fade (1.2 → 1.6) leaves D8 fully on for half of qrisp_train, where D8 is the term that loses (as on DLSS).

## Cycle CB2: tighter D8 softness fade, pre-registered before any run (2026-12-03)

- **Change from CB b:** D8's softness fade (m0, m1) and the Strength ramp. λ 0.5 and CH 0.5 kept.
  - **CB e:** ramp a (0.8–1.6), fade (1.0, 1.3)
  - **CB f:** ramp a, fade (0.9, 1.2)
  - **CB g:** ramp b (1.2–2.0), fade (1.2, 1.6)
  - **CB h:** ramp b, fade (1.0, 1.3)
- **Same data and rules as cycle LL.** Caveat: the fade range was motivated by the qrisp_train failure of CB b (an input statistic, not a score sweep), so qrisp_train is selection data for this cycle; promotion needs unscored data (the remaining QRISP training scenes).

### Cycle CB2: result (screen run once on the 11 sets) — no variant advances

`claude_p17cb2_cb2_<split>.json`, `claude_p17cb2_rule.json`. The tighter fade removes the qrisp_train loss (all variants −0.1 to −0.3% there). Means (g_mid 1.15 / 1.25, g_grad 1.15 / 1.25): CB e −1.02 / −1.86 / −0.90 / −1.49; CB f −1.00 / −1.60 / −0.89 / −1.32; **CB g −1.01 / −2.03 / −0.91 / −1.58** (selected; LOSO −2.02%; detail −0.02, g_hf 0.0%, oor −0.4%); CB h −1.01 / −1.62 / −0.91 / −1.30. **All fail "no set above +0.5%" on arm_nss at g_mid 1.15 only** (CB g +0.57%, g_grad 1.15 +0.49%). Every other set is ≤ +0.21% at every target.

Component read-out on arm_nss at g_mid 1.15 (existing files): D7 +0.28%, CH 0.5 +0.18%, E1 cap +0.08%, i.e. additive. CH's gain is on soft spatial upscales (SRGD −1.75%, BSDS −0.73%), where regional m is high; temporal-upscaler output keeps chroma detail.

## Cycle CB3: chroma term gated by regional softness, pre-registered before any run (2026-12-03)

- **CB i:** CB g with the CH 0.5 term multiplied by clamp((m − 0.9) / 0.4, 0, 1) (m = regional softness, as for D8's fade).
- **CB j:** same with clamp((m − 1.0) / 0.4, 0, 1).
- **CB k:** CB g without CH (ablation).
- Same data and rules. Caveat: arm_nss's light-intensity result motivated this cycle (third iteration on these 11 sets); a pass gives Tier-2 eligibility only, and promotion needs unscored data.

### Cycle CB3: result (screen run once on the 11 sets) — no variant advances; iteration on these sets stops here

`claude_p17cb3_cb3_<split>.json`, `claude_p17cb3_rule.json`. Means (g_mid 1.15 / 1.25, g_grad 1.15 / 1.25), worst set per target:

| Variant | Means | Worst set | LOSO g_mid 1.25 |
|---|---|---|---|
| CB i (CH gated m 0.9–1.3) | −0.98 / −1.98 / −0.89 / −1.53 | +0.36 / +0.25 / +0.28 / −0.20 | |
| **CB j (CH gated m 1.0–1.4)** | **−0.98 / −1.96 / −0.88 / −1.51** | +0.34 / +0.25 / +0.26 / −0.18 | −1.81 |
| CB k (no CH) | −0.89 / −1.76 / −0.73 / −1.28 | +0.34 / +0.25 / +0.45 / +0.19 | |

- Gating the chroma term by softness fixes the arm_nss light-intensity excess (+0.57 → +0.34%) and keeps the SRGD / BSDS gain, but the g_mid 1.15 mean moves from −1.01 to −0.98%. **Selected CB j fails only "g_mid mean ≤ −1.0" (−0.98%)**; every other rule passes, no set is above +0.34% at any target, artefacts are neutral (detail −0.02, g_hf 0.0%, oor −0.4%).
- **Decision:** three iterations (CB, CB2, CB3) have each fixed one set's excess on the same 11 sets; continuing would fit the thresholds. **CB j is frozen as the leading development candidate** (the most robust found in this project: worst set +0.34%, mean −1.0 / −2.0% at light / strong intensity), **not advanced under the rule**. What would settle it is a pre-registered run on unscored data (the remaining 7 QRISP training scenes through the same TAAU and calibration procedure), plus a Tier-2 build to measure its cost (P17h_cs + shock step + softness-gated chroma term).

## Tier-2 preparation for CB j: shader-feasible shock sign (pre-registered equivalence screen, 2026-12-03)

CB j did not pass the advance rule (by 0.02 at one target); this build is exploratory, to measure its cost, and changes no verdict. The mirror's shock step takes the sign of the second derivative along the gradient of Gaussian(1)-blurred luma (7×7 blur, then a 3×3 stencil): too costly in the main pass. **CB j3** computes it from the 3×3 neighbourhood the HQ pass already reads: Sobel gradient, Sobel-smoothed second differences (xx = ((nw − 2n + ne) + 2(w − 2c + e) + (sw − 2s + se)) / 4, yy likewise, xy = (nw − ne − sw + se) / 4). Everything else is CB j. **Equivalence rule:** CB j3's means within ±0.1% of CB j at every target on the 11 sets and no set more than +0.2% worse than CB j; otherwise CB j3 is judged on its own numbers.

**Result (run once, `claude_p17cbj3_*`):** CB j3 is **not equivalent**: means −0.70 / −1.31 / −0.85 / −1.42% vs CB j −0.98 / −1.96 / −0.88 / −1.51%; dev +0.79% at g_mid 1.25 (CB j −2.3% set mean), val −0.25% vs −2.8%; better on qrisp_test (−1.3 to −1.8%). The unsmoothed 3×3 Hessian makes the shock side decision noisy. Judged on its own numbers it fails (g_mid 1.15 −0.70%, dev +0.79%).

**CB j5 (pre-registered, same equivalence rule):** the shock sign from luma blurred with the 3×3 binomial kernel ([1, 2, 1]/4 separable, replicate border; σ ≈ 0.7), then the mirror's central-difference gradient and Hessian on that: 5×5 support, available to the compute pre-pass's shared-memory tile.

**CB j5 result (run once, `claude_p17cbj5_*`):** means −0.93 / −1.91 / −0.88 / −1.54% (CB j −0.98 / −1.96 / −0.88 / −1.51%; within ±0.1 at every target), worst set +0.23% (CB j +0.34%), artefacts neutral; but dev and val are up to +0.6% worse than CB j at single targets, so it is **not equivalent** under the rule. On its own numbers it fails only g_mid 1.15 mean ≤ −1.0 (−0.93%).

## Fresh validation of CB j on the remaining QRISP training scenes — pre-registered 2026-12-03, before any of these archives was downloaded

- **Data:** the seven QRISP training archives not yet used (FloodedGroundsBridges, ScifiBase, ScifiBaseNightStartStop, ScifiBaseStartStop, SunTemple, SunTempleBush, SunTempleLamps), owner-downloaded. Same extraction (540p jittered/unjittered colour, motion vectors, camera data; 1080p Enhanced), same TAAU, same per-scene convention measurement (motion-vector assignment/sign/scale by warp error; jitter sign by phase correlation, magnitude 0.5 unless the phase-correlation estimate lies outside 0.35–0.75 on that scene, in which case the scene is reported and excluded), 12 evenly spread segments per scene, frame 29, same tiles and acceptance rule. **De-duplication before scoring:** any segment whose frame-0 jittered colour is identical (or within 0.5 codes mean absolute difference) to a segment of a scene already scored (FloodedGrounds, ScifiFacility, CBApocalypse, or an earlier archive in this list) is dropped.
- **Families** = archive scene. **Groups** = base scene: FloodedGrounds (Bridges), ScifiBase (three archives), SunTemple (three archives); a group's value is the mean of its archives' family means; "mean" below is the mean over the 3 groups.
- **Candidates:** **CB j** (frozen 2026-12-03, `set_cbj3` "CB j"; the promotable candidate). CB j5 (shader-feasible shock sign) is scored alongside; it can stand in for CB j in the build only if both pass.
- **Criterion (as cycle PS's fresh criterion):** group mean ≤ −1.0% at g_mid 1.25 and ≤ −0.5% at g_grad 1.25; ≤ +0.3% at g_mid 1.15 and g_grad 1.15; no family above +1.5% at any target; mean detail RMSE change ≤ +0.1; g_hf ≤ +2%; oor ≤ +5% at matched g_mid. At least 2 of the 3 groups must have ≥ 18 accepted tiles, otherwise the run is void.
- **If CB j passes:** Tier 2/3 (shader build, parity, compile matrix, warnings, RTI/RGA, timing in normal and Performance Mode, HUD / probes / temporal), then the owner's decision on promotion with cost. **If it fails:** CB j is retired and P16 stays.

### Fresh validation of CB j: data preparation (recorded before any sharpener was scored on these scenes)

- All 13 archive parts verified with 7-Zip (all volumes present, no errors); extracted the pre-registered folders. Segments: FloodedGroundsBridges 20, ScifiBase 41, ScifiBaseNightStartStop 20, ScifiBaseStartStop 21, SunTemple 36, SunTempleBush 11, SunTempleLamps 21.
- **De-duplication:** no segment's frame 0 matches any segment of an already scored scene or an earlier archive (≤ 0.5 codes).
- **Conventions** (`claude_p17cbv_qrisp_train2_calib.json`): motion vectors R horizontal / G vertical negated / scale 1 on the five moving scenes (warp error 0.0012–0.0265 vs 0.0021–0.0708 without warp), identical to the first three training scenes. Jitter: sign −x / +y everywhere; phase-correlation magnitude 0.45–0.67, all inside the pre-registered 0.35–0.75, so 0.5 is used and no scene is excluded.
- **Deviation (recorded now):** ScifiBaseNightStartStop and SunTempleBush are nearly static; on SunTempleBush every convention is within 2% of no warp, and the measurement picked scale 0.5 by 0.002% of error. That is indeterminate, so the scale is set to 1 (the convention of the other six scenes). The measured value is kept in the file.

### Fresh validation of CB j: result (run once, 2026-12-03) — fails; CB j retired, P16 retained

Acceptance (`claude_p17cbv_qrisp_train2_accept.{json,log}`): FloodedGroundsBridges 2/36 tiles (low-pass median 8.6), ScifiBase 18, ScifiBaseNightStartStop 20, ScifiBaseStartStop 18, SunTemple 29, SunTempleBush 8/33, SunTempleLamps 24; groups 2 / 56 / 61 tiles, so the run is valid (2 of 3 groups ≥ 18). Scores: `claude_p17cbv_cbv_qrisp_train2.json`, verdict `claude_p17cbv_criterion.json` (`_p17cbv_criterion.py`).

Relative LPIPS vs P16, group means (FloodedGrounds / ScifiBase / SunTemple) and their mean:

| Target | CB j groups | **CB j mean** | CB j5 mean | Rule |
|---|---|---|---|---|
| g_mid 1.15 | −0.18 / −0.28 / −0.20 | **−0.22** | −0.26 | ≤ +0.3 ✓ |
| g_mid 1.25 | +1.11 / −0.07 / +0.54 | **+0.53** | +0.46 | ≤ −1.0 ✗ |
| g_grad 1.15 | −0.06 / −0.23 / −0.23 | **−0.18** | −0.20 | ≤ +0.3 ✓ |
| g_grad 1.25 | +0.96 / −0.47 / +0.07 | **+0.19** | +0.13 | ≤ −0.5 ✗ |

- Worst family +1.11% (FloodedGroundsBridges, 2 tiles; ≤ +1.5 ✓); detail −0.004, g_hf +0.3%, oor −0.3% ✓. **CB j fails both strong-intensity rules; CB j5 likewise.** CB j is retired; **P16 stays production.** No shader build.
- Information only (not a rule): without the 2-tile FloodedGrounds group, CB j's means are −0.24 / +0.24 / −0.23 / −0.20%: still far from the bar.
- **Reading:** at light intensity CB j is better than P16 on all 7 new families (−0.1 to −0.5%), so the light-intensity robustness the CB cycles targeted did transfer, but its size (−0.2%) is a fifth of the development estimate (−1.0%). At g_mid 1.25 the development gain (−2.0%) did not transfer (+0.5%), as with P17h (cycle PS). Strong-intensity gains on the development sets have now failed on fresh temporal-reconstruction data for every P17 candidate; light-intensity gains transfer only at ~0.2%.

**Data search after the CB j run (2026-12-03, two extended web searches):** no public set of paired DLSS / FSR / XeSS output with native references was found beyond those already used. The leads returned were QRISP and Arm's Neural Graphics Dataset (both spent), the radiance-demodulation SR work (Li et al. 2023; no released benchmark), and support lists or editorial comparisons without image data. Further promotion work is blocked on new independent data (owner captures, a new public release), extra engine inputs (motion vectors / depth through a ReShade add-on), or a human A/B evaluation.

**Engine-input path (search, 2026-12-03):** ReShade's add-on API can expose game render targets, including motion vectors, to effects; per-game helpers exist (e.g. the FO4 ReShade Helper add-on), and a shared G-buffer naming convention for add-ons has been proposed on the ReShade forum. Without an add-on, motion must be estimated in-shader (open optical-flow shaders exist, e.g. Marty McFly's published motion-estimation gist; execution time is their stated drawback). For Acuity this means a multi-frame path (M1 showed −1.2% at g_mid 1.25 on QRISP with estimated flow, development data only) would be per-game when using true motion vectors, or costly when estimating them, and its validation would still need unscored temporal sequences. Recorded as the main open architectural direction; not started.

### M3: engine motion vectors vs estimated flow for multi-frame fusion (Tier 1 information test; pre-registered 2026-12-03 before any run)

- **Question:** would a ReShade add-on that passes the game's motion vectors make multi-frame fusion (M1) worth building? This decides whether the engine-input path is worth Tier 2. It cannot promote anything: all 10 QRISP training scenes are already scored (development data).
- **Data:** QRISP training scenes (`qrisp_train` + `qrisp_train2`, same segment picks, exclusions and duplicate removal as `qrisp_train_data.load`), frame 29 scored against 1080p Enhanced, tiles and acceptance as `load`. Two input kinds (families = scene × kind):
  - `taau`: `arm_data` TAAU output (temporal-upscaler case), frames 27–29 kept.
  - `spatial`: unjittered 540p colour, bicubic ×2 in sRGB, 8-bit (spatial-upscaler case).
- **Fusion** (N 2 previous frames, M1's weighting exp(−(|Δluma| / 0.015)²), fused = weighted mean with the current frame), three alignments:
  - `dis`: DIS optical flow on the output frames with the forward-backward check < 0.5 px (M1, what an in-shader estimator approximates).
  - `mv`: the engine's 540p motion vectors (calibrated convention), bilinear to 1080p, chained for t−2.
  - `mv_clamp`: `mv`, then each warped frame clamped to the current frame's 3×3 min/max (the usual shader ghosting guard).
- **Read-out:** P16 on single vs fused at matched g_mid 1.0 / 1.15 / 1.25 (M1's grid), relative LPIPS and band-pass detail RMSE, mean over base-scene groups per kind.
- **Rule (fixed now):** the engine path is worth Tier 2 only if, on at least one input kind, `mv` or `mv_clamp` is ≤ −1.0% at g_mid 1.15 and 1.25, at least 0.5 points better than `dis` at both, with detail RMSE change ≤ +0.1. Otherwise the add-on route is recorded as not worth its per-game cost for Acuity.
- **Cancelled (2026-12-03) before any result:** the owner ruled out the motion-vector add-on route, so the question M3 answers no longer decides anything. No result was produced; `_p17m3_engine_mv.py` is kept for reference.

### Owner captures (pre-registered 2026-12-03, before any capture exists)

- **Data:** `bench/ext/owner_captures/<Game>_loc<NN>_<mode>.png` (ignored; never committed). `native` = reference (native DLAA/TAA or a DSR/4K render downsampled to the output resolution); every other mode is an upscaler output (e.g. `dlssQ`, `dlssP`, `fsrQ`) of the same frame and resolution. Lossless PNG, SDR, ReShade, in-game sharpening, motion blur, grain, chromatic aberration, vignette and DOF off. Loader `owner_capture_data.py`.
- **Split (fixed now):** per game, sorted locations alternate `cap_dev` (1st, 3rd, …) / `cap_test` (2nd, 4th, …). `cap_dev` is development data; `cap_test` is run once per frozen candidate. Tiles: 3 × 2 grid of 512² (3 × 1 at 1080p) centred; acceptance as `fh6_data`. Families = game × mode; groups = game.
- **Promotion criterion on `cap_test`** (relative LPIPS vs P16 at matched intensity, `_ng_matched`, mean over games of the game's mean over modes): ≤ −1.0% at g_mid 1.25, ≤ −0.5% at g_grad 1.25, ≤ +0.3% at g_mid / g_grad 1.15; no family above +1.5% at any target; detail RMSE change ≤ +0.1; g_hf ≤ +2% and oor ≤ +5% at matched g_mid; plus the shader pipeline (parity, compile matrix, 0 warnings, timing). **Void** unless at least 2 games have ≥ 18 accepted `cap_test` tiles.
- Candidates may be developed on `cap_dev` and every earlier set; the candidate and its settings are frozen (SHA recorded here) before `cap_test` is loaded.

## Goal reset 2026-12-03 (evening): holistic evaluation framework v2

The owner replaced the /goal: unseen footage is desirable but not mandatory; promotion is on the totality of evidence (reference metrics are supporting evidence, no automatic rejection on a self-imposed percentage threshold); criteria are fixed and justified before testing; uncertainty, conflicts and overfitting are disclosed. The owner-capture split above stays available but is not required.

**Operating points (measured, P16 `P15 HQ` series, mean g_mid per set):** default Strength 0.80 gives g_mid 1.14–1.21 on all 12 sets; the Sharp preset (1.85) gives about 1.21–1.36. So **g_mid / g_grad 1.15 = the default operating point** and **1.25 = strong presets**.

**Disclosure:** these criteria are written after CB j's and P17h's results were known. They are derived from what the goal asks (default use first, no single-metric decision, no unacceptable regressions), not tuned to pass or fail either candidate, and they apply unchanged to every later candidate.

**Evidence lines and promotion rule (all must hold):**
1. **Default point, reference metrics** (g_mid 1.15 and g_grad 1.15; LPIPS and DISTS, matched intensity vs P16, 12 sets = the 11 development sets + `qrisp_train2`): pooled set mean favours the candidate on both metrics; the in-domain game-output group (`qrisp_test`, `qrisp_train`, `qrisp_train2`, `arm_nss`, `fh6_dev`: temporal or neural upscaler output of real renders) also favours it on both; no single set worse than +1.0% on either. *Why:* most users run the default; two independent learned metrics limit single-metric overfitting; the in-domain group is where Acuity is used.
2. **Strong point** (1.25): pooled mean not worse on either metric, and the in-domain group not significantly worse (95% paired bootstrap interval over families, the independent unit, includes 0 or lies below). *Why:* strong presets are a minority use; a regression has to be distinguishable from family-to-family noise before it counts.
3. **Artefacts at matched g_mid 1.15 and 1.25:** overshoot (oor) ≤ +5% and g_hf ≤ +2% relative to P16 (unchanged from earlier cycles); also reported: the matched-artefact read-out (useful sharpening reached at P16's overshoot).
4. **Detail fidelity:** band-pass detail RMSE change ≤ +0.1 codes (unchanged).
5. **Temporal:** on QRISP TAAU sequences (frames 20–29, engine motion vectors, disoccluded pixels excluded by a luma test), the temporal-error amplification (RMS of frame-to-warped-previous-frame difference, output / input) at matched default intensity ≤ P16 × 1.05. *Why:* sharpening amplifies temporal-upscaler shimmer; LPIPS on single frames cannot see it.
6. **Visual:** fixed crops, chosen by rule before viewing candidate output (per in-domain set: the 2 tiles with the highest input mid-band energy and the 1 with the highest gradient RMS), P16 vs candidate at both points, inspected side by side. No new artefact class (ringing, halos, aliasing, colour fringes, flattened texture). Subjective; recorded as such.
7. **Shader:** full pipeline (parity, compile matrix, 0 warnings), HQ GPU time ≤ 1.5 × P16 HQ at 1440p on the RTX 5070 (quality first, still real-time).

### v2 temporal findings and the TS probe (2026-12-03)

- **Temporal line, P16 vs CB j** (`_v2_temporal.py`, `claude_v2_temporal_cbj.{json,log}`; 10 QRISP scenes × 6 segments, frames 22–29, 94% of pixels counted): temporal-error amplification (output / input) at matched g_mid 1.15: P16 1.353, CB j 1.353; at 1.25: P16 1.778, CB j 1.732 (CB j lower on 9 of 10 scenes). Criterion 5 holds for CB j.
- **Finding:** both sharpeners raise TAAU frame-to-frame error by ~35% at the default and ~78% at strong presets. This is a large, visible weakness (shimmer) that no single-frame metric measured.
- **Where the error lives** (`_v2_temporal_spectrum.py`, `claude_v2_temporal_spectrum.json`): temporal-error / image power rises from −21 dB at 0.10–0.15 c/px to −11 dB at 0.30–0.35 and −8 dB at 0.45–0.50. A gain profile weighted toward 0.1–0.3 c/px should raise perceived sharpness while amplifying temporal error less.
- **TS probe (written before the run):** P16 with Stability 0.85 and 1.0 (mirror default 0.73) on the temporal line and the 12-set perceptual line. Question only: how much of the amplification P16's own Nyquist protection removes, and at what single-frame cost. A retune is not an algorithmic result; it sets the bar for a shaped-gain candidate.
- **TS result** (`claude_v2_temporal_ts.{json,log}`): higher Stability is *worse* at matched sharpness: amplification at g_mid 1.15 is 1.47 (0.85) and 2.08 (1.0, few segments reach 1.15) vs 1.35. Nyquist protection removes mid-band gain faster than temporal error. No retune; the gain profile itself has to change.

### Cycle TQ: smoothed high-pass terms (pre-registered 2026-12-03, before any run)

- **Method:** P16 with both high-pass terms (pixel-scale detail and band) Gaussian-smoothed (σ 0.5 / 0.7 / 0.9 px) before P16's gates, support and limiter, so the added energy moves from 0.35–0.5 c/px toward 0.1–0.3 c/px. Strength grid 0.4–6.4 (smoothing lowers the gain; a shipping version would fold the factor into the constant).
- **Stage 1 (temporal screen):** a variant continues only if its amplification at matched g_mid 1.15 and 1.25 is at least 5% below P16's.
- **Stage 2:** survivors run on the 12 sets (LPIPS, DISTS); selection = the variant passing lines 1–4 with the lowest default-point amplification; then lines 6–7.
- **TQ stage 1 result** (`claude_v2_temporal_tq.{json,log}`): amplification at matched g_mid 1.15: P16 1.353, TQ0.5 1.245, TQ0.7 1.195, TQ0.9 1.186; at 1.25: 1.778 / 1.526 / 1.401 / 1.376. All three pass stage 1 (−8 to −12% at the default, −14 to −23% at strong; the *excess* shimmer over the input roughly halves). Stage 2 started.
- **CB j, lines 1–4 on 11 sets** (`claude_v2_cbj_<set>.json`, `claude_v2_criterion_cbj.json`; gameir_test crashed out of GPU memory while another job ran and is being rerun): all rules pass. Default point: pooled LPIPS −0.99% / DISTS −2.07%, in-domain −0.56% / −1.77%; strong: pooled −1.89% / −4.46%, in-domain −1.93% / −6.17%. Worst set +0.36% LPIPS (qrisp_train2, g_mid 1.25), where DISTS reads −1.44%. Disclosure: qrisp_train2 here is a per-scene mean (+0.36%); the earlier fresh check used base-scene groups (+0.53%). The in-domain interval is a bootstrap over pooled families, so it is not centred on the mean of set means.
- **TQ stage 2 on 10 sets** (gameir sets pending; `claude_v2_tq_<set>.json`): every variant fails lines 1–2. In-domain LPIPS at g_mid 1.15: TQ0.5 +4.2%, TQ0.7 +10.4%, TQ0.9 +15.3%; DISTS +0.5 / +3.2 / +5.6%; pooled DISTS −1.5 / −0.2 / +1.6%. Detail RMSE and overshoot improve (TQ0.5: detail −0.52, oor −5%, g_hf −16%). At matched mid-band gain the reference metrics prefer P16's high-frequency boost: TQ trades crispness for stability.
- **Matched-temporal read-out (pre-registered here, before computing):** the goal asks for stronger useful sharpening at equivalent artefact levels; shimmer is an artefact. On the two sets that have both lines (`qrisp_train`, `qrisp_train2`, same scenes), each series' temporal amplification and its LPIPS / DISTS are both functions of g_mid. At amplification levels 1.2 and 1.3 (both reached by every series), compare g_mid reached and relative LPIPS / DISTS vs P16 at the same shimmer, per scene, mean over base-scene groups. Reported as evidence (it does not override lines 1–7); if a TQ variant is better at equal shimmer on both metrics, a spatially adaptive TQ (smoothing only where temporal error is likely) becomes the next cycle.
- **Matched-temporal result** (`_v2_matched_temporal.py`, `claude_v2_matched_temporal_tq.json`; 10 scenes): at equal shimmer (amplification 1.2 / 1.3) TQ reaches more mid-band gain (TQ0.5 g_mid 1.137 / 1.177 vs P16 1.108 / 1.141; TQ0.9 1.165 / 1.217), but the reference metrics are still not better: TQ0.5 LPIPS +0.65 / +1.39%, DISTS +0.11 / +0.46%; TQ0.7 +4.8 / +6.0% and +2.7 / +3.2%. Uniform smoothing is too blunt. **TQ is not advanced.**
- **Next (diagnosis before any new candidate):** `_v2_shimmer_predict.py` — can single-frame features (gradient, 3×3 span, P16's Nyquist ratio, 0.35–0.5 c/px local energy, coherence, correction size) predict where P16 adds temporal error? If the added error concentrates in a small, predictable share of pixels, an adaptive TQ (smooth only there) is the next cycle.
- **CB j, lines 1–4 on all 12 sets** (gameir_test rerun with `NG_CHUNK=4`; chunked scoring verified identical to full-batch: max output difference 0, metrics equal to 7 digits): all pass. Pooled LPIPS / DISTS: −0.92 / −1.91% (g_mid 1.15), −0.82 / −2.01% (g_grad 1.15), −1.77 / −4.15% (g_mid 1.25), −1.39 / −3.70% (g_grad 1.25). With line 5 (temporal) already passing, CB j goes to line 6 (visual) and line 7 (shader build, parity, timing).
- **Shimmer predictability** (`_v2_shimmer_predict.py`, `claude_v2_shimmer_predict.{json,log}`; 30 segments × 7 frame pairs, 20k pixels each, P16 at Strength 0.8): the extra temporal error P16 adds is concentrated on strong edges. Share of the added error energy in the top 10% / 25% of pixels ranked by: 3×3 span 0.69 / 0.86, gradient 0.65 / 0.84, 0.35–0.5 c/px local energy 0.67 / 0.84, |correction| 0.62 / 0.78, Nyquist ratio 0.12 / 0.21, coherence 0.15 / 0.30. Span percentiles on these frames: 50% 0.022, 75% 0.053, 90% 0.117, 95% 0.184.

### Cycle ATQ: contrast-adaptive temporal quietness (pre-registered 2026-12-03, before any run)

- **Rationale:** two-thirds of P16's added shimmer comes from the 10% highest-contrast pixels, while TQ's single-frame cost came from smoothing everywhere. Act only on strong edges (span from the 3×3 range P16 already computes, so it is shader-feasible).
- **Variants** (both high-pass terms, before gates and limiter; w = clamp((span − a) / (b − a), 0, 1)):
  - ATQ a: hp + w (G₀.₉ ∗ hp − hp), ramp 0.06–0.15.
  - ATQ b: as a, ramp 0.04–0.10.
  - ATQ c: hp × (1 − 0.5 w), ramp 0.06–0.15 (contrast-adaptive reduction instead of smoothing).
- **Stages:** as cycle TQ (stage 1: amplification ≥ 5% below P16 at matched g_mid 1.15 and 1.25; stage 2: lines 1–4 on the 12 sets; selection = passing variant with the lowest default-point amplification), plus the matched-temporal read-out. A passing ATQ is then combined with CB j (cycle CBQ) before any shader work.
- **ATQ stage 1** (`claude_v2_temporal_atq.{json,log}`): amplification at g_mid 1.15 / 1.25: P16 1.353 / 1.778; ATQ a 1.293 / 1.585 (−4.4 / −10.9%); ATQ b 1.268 / 1.529 (−6.3 / −14.0%); ATQ c 1.400 / 1.814 (worse: halving the strong-edge term needs more Strength, which adds shimmer elsewhere). Only ATQ b passes stage 1 as written; ATQ a misses the default-point bar by 0.6 points and is reported in stage 2 for information. Stage 2 running for all three.

### Cycle CBQ: CB j + contrast-adaptive smoothing (pre-registered 2026-12-03, before any CBQ run)

- **Candidates:** CBQ a / CBQ b = CB j with ATQ a / ATQ b's span-ramped G₀.₉ smoothing applied to both high-pass terms after CB j's own modifications (`v2_sets.cbq`). With the ramp disabled CBQ reproduces CB j exactly (max |diff| 0 at S 0.8 / 1.6 / 2.4).
- **Runs:** temporal line, then lines 1–4 on the 12 sets (`set cbq`: P16, CB j, CBQ a, CBQ b).
- **Choice of the P17 candidate (fixed now):** among CB j, CBQ a, CBQ b, those passing lines 1–5 are eligible; pick the one with the lowest default-point temporal amplification. If its single-frame read-out (pooled LPIPS + DISTS at the four targets) is worse than CB j's by more than it gains in amplification relative to P16, measured in the same units (percent), pick CB j. Then line 6 (visual) and line 7 (shader) decide promotion.
- **Line 6 for CB j** (`_v2_visual.py`, crops in `bench/ext/v2_visual/` (ignored), zoom sheet `zoom_cbj_strong.png`): 15 rule-chosen tiles (strong row missing on 2 Bistro tiles: g_mid 1.25 not reached). P16 and CB j are indistinguishable at 2× and 4× zoom; the ×8 difference map shows thin lines on edges and text only. Strong-row |CB j − P16|: mean 0.12–1.11 codes, 99th percentile 2–15 codes. **No new artefact class (pass), and no visible improvement either:** CB j's gain is metric-level only. A visibly better P17 needs the shimmer reduction (cycle CBQ).
- **ATQ stage 2** (`claude_v2_criterion_atq_{a,b}.json`, `claude_v2_matched_temporal_atq.json`): both fail lines 1–2. In-domain LPIPS at g_mid 1.15: +4.5% (a), +6.9% (b); BSDS natural photos +24% / +28% (strong edges softened). DISTS favours them slightly (pooled −2.4 / −2.1%). At equal shimmer: ATQ a LPIPS +1.2 / +1.5%, DISTS −0.8 / −1.0%. **Rejected.**
- **Calibration of the temporal line** (`_v2_temporal_ref.py`, `claude_v2_temporal_ref.json`): the 1080p reference sequence's own warped frame-to-frame error is **5.8×** the TAAU input's (4.3–8.5× per scene), under the same motion vectors and mask. The line therefore mixes genuine detail (sharper content changes more between frames, and bilinear-upsampled 540p motion vectors warp sharp content imprecisely) with shimmer. **Correction to the earlier reading:** "P16 adds 35% shimmer" overstated the artefact; amplification below the reference's cannot be read as artefact on its own. Lines 5's role is revised (recorded before any further temporal result): it stays a no-worse-than-P16 guard, and shimmer claims need a static-camera measurement where the reference should be nearly constant (next).
- **Cycle CBQ cancelled before any result** (2026-12-03): ATQ, its added component, failed lines 1–2 on its own, so CBQ could only carry that loss into CB j. Can be rerun from `set cbq` if a later finding makes it relevant.

### NN1: small restoration CNN, cross-set information test (pre-registered 2026-12-03, before any training)

- **Why:** every hand-designed cycle since P16 gains ≤ ~2% LPIPS and is invisible at 4× zoom. The one architecture class not yet tried at scale is a learned restoration network on the image itself (L1 was a 153-weight net on P16's band map, 600 steps). Real-time CNN shaders of this size exist (FSRCNNX- and Anime4K-style mpv shaders). This is an information test: how much can a real-time-sized network gain on sets it never saw?
- **Model:** y = x + α · net(x), net = conv3×3(3→C) → 4 × [ReLU → conv3×3(C→C)] → ReLU → conv3×3(C→3), last layer zero-initialised (starts at identity); C = 8 (≈2.7k MAC/px) and C = 16 (≈10k MAC/px); receptive field 13 × 13.
- **Training:** loss LPIPS(alex) + 0.5 · L1 (pixel term to limit hallucination), α = 1; random 128² crops with flips, sets weighted equally, Adam 2e-4, 4000 steps, batch 16.
- **Folds (cross-set; every score is on sets the model never saw):** fold A trains on `qrisp_test, qrisp_train, fh6_dev, dev, bsds_val, gameir_train` and is scored on `qrisp_train2, arm_nss, val, splat_dev, srgd_test, gameir_test`; fold B the reverse.
- **Read-out:** each held-out set at matched g_mid / g_grad 1.15 and 1.25 vs P16 (α swept 0.25–3 as the intensity control), LPIPS and DISTS, plus overshoot and detail (framework v2 lines 1–4 on the union of held-out scores, i.e. all 12 sets once each).
- **Decision (fixed now):** a CNN path is worth Tier 2 (shader prototype, timing, temporal and visual lines) only if the held-out read-out passes lines 1–4 **and** improves on CB j by at least 2 points of pooled LPIPS or DISTS at both the default and strong points; otherwise the learned direction is recorded as not transferring at this size.

### NN1: result (run once, 2026-12-03) — fails; the learned direction does not transfer at this size

Read-out `_v2_criterion.py` on the 12 held-out scores (`research/claude_v2_nn1_<set>.json`, `claude_v2_criterion_nn1_C{8,16}.json`). Relative to P16 at matched intensity, pooled LPIPS / DISTS (%):

| | g_mid 1.15 | g_grad 1.15 | g_mid 1.25 | g_grad 1.25 | detail Δ | oor (g_mid 1.15) |
|---|---|---|---|---|---|---|
| NN1 C8 | +18.5 / +13.3 | +13.0 / +10.5 | +24.4 / +16.0 | +33.7 / +22.9 | +1.7 | +190% |
| NN1 C16 | +27.2 / +18.6 | +18.2 / +13.5 | +50.9 / +32.1 | +44.0 / +29.0 | +2.4 | +200% |

Both fail lines 1, 2 (C8), 3 and 4; the pre-registered decision applies (no Tier 2). The per-set pattern is the informative part: where the training fold held the **same source** (gameir_train → gameir_test, qrisp_test/train → qrisp_train2) the network gains a lot (gameir_test −26 to −33% LPIPS, qrisp_train2 −14 to −17%); every other held-out source loses, often heavily (bsds_val +64 to +76%, dev +62 to +112%, splat_dev +27 to +152%, fh6_dev +23 to +56%), with ~3× P16's overshoot. A small CNN learns the degradation of its training source rather than a general restoration; a shader cannot know the source, so this is not a production path. It would also miss line 7 (≈2.7k–10k MAC/px vs P16's few hundred ALU ops). Not pursued further.

### Static-camera flicker (temporal calibration follow-up, 2026-12-03)

- **Static segments** (`_v2_static_scan.py`, `claude_v2_static_scan.json`): of the 233 de-duplicated QRISP training segments, 2 have zero engine motion over frames 22–29 (ScifiBaseStartStop/0011, SunTemple/0032); the next is SunTemple/0012 (p99 2.7 px per frame); every other segment moves ≥ 12 px per frame at the 99th percentile.
- **Result** (`_v2_static_flicker.py`, `claude_v2_static_flicker_cbj.json`; frame-to-frame RMS luma change without warp, lighting changes ≥ 0.03 excluded): the reference changes **less** than the TAAU input (0.68× and 0.34×), so the input's frame-to-frame change on a still camera is TAAU flicker, not content. P16 amplifies it **1.42 / 1.61×** at g_mid 1.15 and **1.88 / 2.10×** at 1.25; CB j 1.41 / 1.60× and 1.79 / 1.97×. On a still camera the shimmer finding stands, unconfounded.
- **Shipping correction history** (`ACUITY_TEMPORAL=1`, opt-in, compute path; `candidate_ref.sequence`, 60 fps, inline run): at g_mid 1.15 amplification 1.41 → 1.20 (Stability 0.5) / 1.15 (1.0) on ScifiBaseStartStop/0011, 1.61 → 1.25 / 1.17 on SunTemple/0032, 1.25 → 1.12 / 1.09 on SunTemple/0012; at 1.25: 1.88 → 1.53 / 1.48, 2.09 → 1.53 / 1.41, 1.51 → 1.29 / 1.25. It removes 55–75% of the added flicker where the camera is still; on moving FH6 sequences it changed amplification by < 1% (W9), and M2 found it neutral for single-frame quality. It is off by default.

## Cycle TH: temporal stabilisation as part of P17 (pre-registered 2026-12-03, before any TH run)

- **Why:** still-camera shimmer is the largest measured, visible P16 weakness that a single-frame metric cannot see, and Acuity already ships a history mechanism (compute path, D3D11+/GL 4.3+/Vulkan) that is opt-in. Goal items addressed: temporal stability and useful sharpening at equal artefact level.
- **Candidates** (mirror; all apply the correction to the current frame, so with no match they equal P16 spatial):
  - **T0:** shipping history, Stability 0.65 (its UI default). **T1:** shipping history, Stability 1.0.
  - **TH a:** shipping history with a longer half-life (cap 70.77 → 200 ms at Stability 1) and radius ×2 (0.003 + 0.32·span, cap 0.064). Constants only; same match test.
  - **TH b:** stabilised-input correction: x̃ = x + w·(clamp(h, min₃ₓ₃ x, max₃ₓ₃ x) − x) per channel, w = 2^(−ms / (200 ms · match)), match from the shipping 5-tap luma test against h; the correction is computed from x̃ (full P16 analysis) and applied to x; h ← x̃.
- **Data:** QRISP training scenes (`qrisp_train` + `qrisp_train2`, same de-duplication and jitter exclusions as `_v2_temporal.py`). TAAU frames 8–29, history runs from frame 8 at 60 fps (16.7 ms); measurements on frames 22–29. **Still** = the 3 segments above; **moving** = `_v2_temporal.py`'s 6 segments per scene. Strength grid as `_v2_temporal.py`'s P16 grid; matched g_mid of frame 29 vs input by interpolation.
- **Read-outs (all vs P16 spatial at matched g_mid 1.15 and 1.25):**
  - S1 still-camera flicker amplification (mean of the 3 segments); also the g_mid each candidate reaches at P16's default flicker (useful sharpening at equal shimmer).
  - S2 still-camera frame-29 LPIPS / DISTS vs the 1080p reference (full frame).
  - M1 moving frame-29 LPIPS / DISTS (full frame), mean over base-scene groups and worst scene.
  - M2 moving warped temporal amplification (line 5 metric).
  - M3 largest per-segment mean |candidate − P16| on moving frames (codes), and visual crops of that segment and of ScifiBaseStartStop/0011 (ghost / trail check).
- **Decision (fixed now):** a candidate is P17's temporal component if S1 is lower than T0's at both points, S2 not worse than +0.5%, M1 group mean ≤ +0.3% with no scene above +1.0%, M2 ≤ P16 × 1.05, and M3 / crops show no trail. Among passing candidates the lowest S1 wins; ties go to the cheaper shader. If only T0/T1 pass, P17 enables the shipping history by default (with the better Stability). The shader then goes through line 7 (timing of the compute + history path vs P16 HQ PS ≤ 1.5×; PS fallback stays where compute is unavailable).
- **Caveat recorded now:** still-camera evidence is 3 segments (2 exactly static) from 2 scenes; it is a narrow sample, and 60 fps only.

### Cycle TH, video-metric line (pre-registered 2026-12-03, after the still-segment frame-29 read-out, before any video-metric score)

- **Why added:** on still segments the single-frame metrics disagree (T0 vs P16 at g_mid 1.15: LPIPS +1.5%, DISTS −1.6%; 8-frame means per segment LPIPS +0.1 to +4.7%, DISTS −2.8 to +3.9%), and neither can weigh shimmer against per-frame sharpness. Two published full-reference **video** metrics can: **ColorVideoVDP** (Mantiuk et al. 2024, MIT; JOD, display `standard_fhd`) and **CGVQM-5** (Jindal et al. 2025, Apache-2.0; calibrated on rendering distortions, CGVQD). Wrapper `bench/video_metrics.py` (tensors in, no encoding; CGVQM: one clip = the whole sequence, mean patch pooling). Sanity checks on SunTemple/0032's reference: identical 10.000 JOD / 100.0; 1-code static noise 9.948 / 93.6; 1-code flicker 9.972 / 91.2; 3-code flicker 9.709 / 53.5; 3×3 box blur 9.603 / 78.3. The CGVQM wrapper reproduces `run_cgvqm`'s arithmetic but was not checked against the authors' demo output (PyAV is not installed).
- **Method:** per segment and series, Strength at g_mid 1.15 and 1.25 interpolated from the TH grid runs (`claude_th_{still,moving}.json`); history from TAAU frame 0 at 60 fps; frames 12–29 (18 frames) scored against the 1080p reference frames; the unsharpened TAAU input is scored as an anchor. Segments: the 3 still ones and the first and middle moving pick of each scene.
- **Read-out and use:** mean JOD and CGVQM difference vs P16 (still and moving separately) and the number of segments where the candidate scores higher. These are supporting evidence for the TH decision (they can resolve the LPIPS / DISTS conflict on still segments); a candidate that is worse than P16 on both video metrics on moving segments fails the motion guard regardless of the other read-outs.

### Cycle TH: still-segment results (2026-12-03)

- **Frame-29 grid read-out** (`_th_summ.py research/claude_th_still.json`; matched g_mid, vs P16): flicker amplification at 1.15 / 1.25: P16 1.42 / 1.84, **T0 1.17 / 1.44**, T1 1.14 / 1.40, TH a 1.09 / 1.29, TH b 1.17 / 1.42. Frame-29 LPIPS / DISTS at 1.15: T0 +1.5 / −1.6%, T1 +2.3 / −1.8%, TH a +5.0 / −0.8%, TH b +1.1 / −1.8%; at 1.25 T0 +0.7 / −2.5%, TH a +5.6 / −2.9%. At P16's default flicker, T0 / T1 reach g_mid 1.25 / 1.26 (useful sharpening at equal shimmer).
- **Video metrics** (`_th_video.py`, `claude_th_video_still.json`; frames 12–29, matched g_mid): every history candidate is within **±0.005 JOD and ±0.6 CGVQM** of P16 (T0 at 1.15: −0.0002 JOD, −0.06 CGVQM; TH b +0.0009 / +0.06; TH a −0.0012 / −0.24, at 1.25 −0.005 / −0.57), with no consistent sign over the 3 segments. For scale, P16 vs the unsharpened input is **+0.05 to +0.08 JOD and +4 to +10 CGVQM** (except SunTemple/0012: −0.0004 JOD, +4.1 CGVQM). Absolute numbers: TAAU still-camera flicker is 0.3–1.3 codes RMS and P16 adds 0.1–0.5 codes.
- **Reading:** the still-camera shimmer that P16 adds is real but small in absolute terms; two published video metrics judge removing it as perceptually neutral, while single-frame metrics disagree with each other on its cost. The shimmer finding is therefore downgraded from "large, visible weakness" to "measurable, small" (correcting the v2 temporal-findings note). The moving-segment read-out completes the cycle's pre-registered decision.

### Video-metric line for CB j (pre-registered 2026-12-03, before any CB j video score)

`_v2_video.py` (`claude_v2_video_cbj.json`): P16 vs CB j, ColorVideoVDP JOD and CGVQM-5 on TAAU frames 12–29 vs the 1080p reference at the Strength matching g_mid 1.15 / 1.25 per segment (from `claude_v2_temporal_cbj.json`); 20 moving segments (first and middle pick per scene) + the 2 static ones. Read-out: mean difference and sign count. Supporting evidence for CB j (framework v2 is unchanged); it counts against CB j if both metrics are worse on average at the default point.

### Cycle TH: moving-segment results and decision (2026-12-03) — no candidate adopted; history stays opt-in

- **Moving segments** (`_th_summ.py research/claude_th_moving.json`; 60 segments, 10 scenes; vs P16 at matched g_mid 1.15 / 1.25): warped amplification P16 1.351 / 1.773, T0 1.341 / 1.758, T1 1.342 / 1.760, TH a 1.350 / 1.777, TH b 1.368 / 1.824. Frame-29 LPIPS / DISTS (group means): T0 +0.20 / −0.05% and +0.19 / −0.21%; T1 +0.24 / −0.03%, +0.26 / −0.20%; TH a +0.28 / +0.03%, +0.44 / −0.02%; TH b +0.25 / +0.36%, +0.44 / +0.96%. Worst group SunTemple (+0.4 to +1.1%). Largest per-segment mean |Δ vs P16|: 0.41 (T0) to 0.88 codes (TH b), all on ScifiBaseStartStop/0016 (the stop-start segment). Without motion vectors the history barely engages in motion, as designed.
- **Decision against the pre-registered rule:** S1 (lower still-camera flicker than T0 at both points) — T1 and TH a pass, TH b ties. **S2 (still frame-29 LPIPS / DISTS not worse than +0.5%) — every candidate fails on LPIPS** (T0 +1.5%, T1 +2.3%, TH a +5.0%, TH b +1.1% at 1.15; DISTS passes for all). M1 passes for T0 / T1 at both points, TH a fails at 1.25 (+0.44%), TH b fails on DISTS. **No candidate qualifies; P17 gets no temporal component.**
- **Holistic check (the goal allows overriding a self-imposed threshold when other credible evidence shows meaningful improvement):** the only evidence for the history is the RMS flicker reduction; both video metrics rate it neutral (±0.005 JOD, ±0.6 CGVQM against +0.05–0.08 JOD for sharpening itself), and LPIPS rates it slightly worse. There is no credible evidence of a meaningful perceptual gain, so the threshold is not overridden. The shipping history stays opt-in (`ACUITY_TEMPORAL=1`) for users who prefer stability on still scenes; its measured effect (still-camera added flicker −55 to −75%, motion neutral) goes into WEAKNESSES W9.

### P17j: shader build of CB j5 (Tier 2, 2026-12-03)

- **Build:** `bench/experimental/AcuityP17j.fx` (SHA-256 `e70363243f5d8860…`) = the P17h build (P17c source + `ACUITY_LIMIT_GROW=0`, `ACUITY_TANGENT_CAP=125`, `ACUITY_TANGENT_DETAIL=1`, `ACUITY_TANGENT_LOCAL=2`, `ACUITY_TANGENT_DETAIL_FADE=1`) plus three switches, all on: `ACUITY_SHOCK` (the packed pre-pass computes the shock side from binomial-3×3-blurred luma in its 5×5 window and stores it as +2 on the tangent-frame length; the main pass adds 0.5·coherence²·(clamp(3×3 max or min − luma, ±1.25|band|) − band) to the band term), `ACUITY_DETAIL_RAMP` (D8 weight × clamp((Strength − 1.2)/0.8)), `ACUITY_CHROMA` (SDR only: colour differences get 0.5·Strength × their band high-pass, limited to their 3×3 range, weighted by clamp((m − 1.0)/0.4), after the luma correction; 25 RGB taps in a uniform-free per-pixel branch). HQ pixel path only; Fast, Lite and the compute/temporal path are P16 (as in P17h). Mirror: `p17_sets.set_cbj5` ("CB j5").
- **Parity** (`_p17j_parity.py`, `claude_p17j_parity.json`; 240 cases, calibration patterns, all colour spaces, presets, Strength 0.4–4, a debug view): 47 over the allowance, of which 20 are the same cases P17h already exceeds (`claude_p17h_parity.json`). The 22 new ones are isolated pixels where the shock side flips on rounding order (the sign of a second derivative near 0 on random patterns): ≤ 0.7 SDR codes in normal output (mean ≤ 0.008), larger only in debug view 5. Negative control (P17h mirror) fails 72 / 72. **Real frames** (`_p17j_realframes.py`, `claude_p17j_realframes.json`; QRISP, NSS, FH6, GameIR crops, Strength 0.8 / 1.6 / 2.4): max 0.44 code, mean ≤ 0.0024 code, no pixel above 0.5 code.
- **Compile:** `compile_matrix.py` 4020 calls, 0 errors (`claude_compile_p17j.json`); `warning_check.py` 1324 D3DCompile entries, 0 warnings (`claude_warnings_p17j.json`).
- **CB j5 under framework v2** (`claude_v2_cbj5_<set>.json`, `claude_v2_criterion_cbj5.json`; the build's mirror, scored once on the 12 sets): pooled LPIPS / DISTS −0.87 / −1.83% (g_mid 1.15), −0.83 / −1.96% (g_grad 1.15), −1.73 / −4.00% (g_mid 1.25), −1.42 / −3.64% (g_grad 1.25); in-domain −0.66 / −1.77% and −2.03 / −6.12%; worst set +0.23% (arm_nss LPIPS, default); oor −0.7 / −0.5%, g_hf +0.1 / −1.5%, detail −0.03 / −0.20. **Lines 1–4 pass**, within 0.15 points of CB j everywhere.

### Video-metric line for CB j: result (2026-12-03)

`claude_v2_video_cbj.{json,log}`, 20 moving + 2 static segments, matched g_mid. **ColorVideoVDP: CB j higher than P16 on 20 / 20 moving segments** at both points: +0.0045 JOD (min +0.0010) at 1.15 and +0.0106 (min +0.0045) at 1.25; static 2 / 2 (+0.0033, +0.0117). **CGVQM-5:** +0.13 (14 / 20 higher, min −0.29) and +0.23 (14 / 20, min −0.26); static +0.14 / +0.48 (2 / 2). Scale: P16 over the unsharpened TAAU input is +0.075 / +0.093 JOD and +7.9 / +10.0 CGVQM, so CB j adds about 6% (default) to 11% (strong) to P16's own gain on ColorVideoVDP and 1.6–2.3% on CGVQM. Small, but the sign is consistent across segments on two independent video metrics, including their temporal channels; this does not count against CB j and supports lines 1–2.
- **Chroma term cost reduction (same output up to bilinear rounding):** the 16 off-axis texels of the chroma band term are read as four 2×2-quadrant means with one bilinear fetch each (as P16's luma band term does; colour differences are linear in RGB), 12 point + 4 bilinear fetches instead of 24. Parity unchanged (real frames max 0.44 code, no pixel > 0.5; calibration 47 / 240 as before); compile 4020 / 0 errors, 1324 / 0 warnings.
- **Timing** (RTX 5070, D3D11, interleaved, HQ default; `claude_timing_p17j*.json`):

| | P16 | P17h | P17j (first build) | **P17j** | no chroma | no shock |
|---|---|---|---|---|---|---|
| 4K | 0.293 ms | 0.628 | 0.821 | **0.713 (2.43×)** | 0.690 | 0.755 |
| 1440p | 0.134 | 0.254 | 0.315 | **0.281 (2.10×)** | 0.275 | 0.291 |
| 1080p | 0.078 | 0.141 | 0.177 | **0.158 (2.04×)** | 0.158 | 0.164 |

  (ablation columns are the first build.) Performance Mode is the same within 3%. HQ fixed (`ACUITY_ADAPTIVE=0`), Fast and Lite are unchanged (no tangent path). The cost over P16 is mostly P17h's full-resolution pre-pass (+0.33 ms at 4K, an RGBA16F write and read). **Line 7 (≤ 1.5× P16 HQ) fails.**
- **Equivalence** (`_equiv_gpu.py`): with `ACUITY_TANGENT=0` P17j is bit-exact with P16 on real frames in all 15 configurations (`claude_equiv_p17j_t0_vs_p16.json`); by default only HQ with ACUITY_ADAPTIVE ≥ 1 on the pixel path differs (`claude_equiv_p17j_vs_p16.json`). P16 is preserved as `bench/baselines/AcuityP16.fx` (`210713ee…`).
- **Size of the per-pixel change at default** (FH6 / Dawnwalker frames, mirror): above 4 codes on 0.2–1.0% of pixels, above 10 codes on 0.01–0.13%, max 45 codes; all from the luma terms (the chroma term is inactive on these sharp frames, m < 1). The largest changes are on long edges where P16 leaves a dotted stipple; P17j's tangent smoothing evens it (crop `bench/ext/v2_visual/p17j_maxdiff.png`, local only). No new artefact class seen.
- **Line 5 for CB j5** (`claude_v2_temporal_cbj5.{json,log}`): amplification 1.3535 vs P16 1.3526 at g_mid 1.15 (≤ ×1.05 ✓), 1.7328 vs 1.7780 at 1.25. **Line 6 for CB j5** (`_v2_visual.py cbv "CB j5"`, the rule-chosen crops in `bench/ext/v2_visual/`): no new artefact class (ringing, halos, aliasing, fringes, flattened texture); at 2× nearest-neighbour the default and strong crops are not distinguishable from P16 (subjective, recorded as such).

## P17 decision (2026-12-03): P17j promoted to production as P17, on the totality of evidence

| Line | Result for CB j5 / P17j |
|---|---|
| 1 default (12 sets, LPIPS + DISTS) | pass: pooled −0.87 / −1.83% (g_mid), −0.83 / −1.96% (g_grad); in-domain favours; worst set +0.23% |
| 2 strong | pass: pooled −1.73 / −4.00%, −1.42 / −3.64%; in-domain −2.0 / −6.1% |
| 3 artefacts | pass: oor −0.7 / −0.5%, g_hf +0.1 / −1.5% |
| 4 detail | pass: −0.03 / −0.20 codes |
| 5 temporal | pass: 1.354 vs 1.353 (default), 1.733 vs 1.778 (strong) |
| 6 visual | pass (no artefacts); differences not visible at 2× |
| 7 shader | parity, compile, 0 warnings pass; **cost fails**: HQ 2.04× (1080p, +0.08 ms), 2.10× (1440p, +0.15 ms), 2.43× (4K, +0.42 ms) |
| Video metrics (supporting) | ColorVideoVDP higher on 20 / 20 moving segments (+0.0045 / +0.011 JOD), CGVQM-5 +0.13 / +0.23 (14 / 20) |

**Why promote despite line 7:** the goal directs promotion on the totality of evidence and not automatic rejection on a self-imposed threshold. The quality evidence is consistent across 12 sets, two image metrics, two independent video metrics (one calibrated on rendering distortions), the temporal line and the artefact measures, with no regression found. The cost stays practical real-time (0.16 ms at 1080p, 0.28 ms at 1440p, 0.71 ms at 4K on an RTX 5070), applies only to HQ with regional adaptation on the pixel path, and **`ACUITY_TANGENT=0` restores P16's HQ bit-exactly at P16's cost**. Fast, Lite, fixed-strength and the compute/temporal path are bit-exact with P16.

**Disclosed limits (they bound the claim):**
- **Size:** the gain is small. About −0.9% LPIPS / −1.9% DISTS at the default and −1.7% / −4.0% at strong presets; ColorVideoVDP adds about 6–11% to P16's own gain over the input. At 2× zoom the outputs are not visually distinguishable; the largest per-pixel changes (≤ 45 codes on ≤ 0.13% of pixels) even out stippled long edges. "Superior" here means consistently measured, not visibly different in side-by-side stills.
- **Overfitting:** the components (D7, shock step, D8 ramp, chroma gate) were selected over about eight cycles on the 11 development sets; framework v2 was written after CB j's results were known (disclosed at the reset). The one pre-registered fresh-data run (QRISP training scenes, before v2) transferred the default-point gain at about a fifth of its development size (−0.2%) and not the strong-point gain (+0.5% LPIPS); in v2 those scenes are the `qrisp_train2` set, where CB j5 is +0.29% LPIPS / −1.49% DISTS at g_mid 1.25.
- **Coverage:** the chroma term is SDR only; the new terms are HQ pixel path only (the compute/temporal path stays P16).
- **Cost:** line 7 is missed by a wide margin; the full-resolution pre-pass (+0.33 ms at 4K) is the main cost and is not reducible without a different architecture (fused compute pass), recorded as open.

## Competitor benchmark of the shipped P17 (owner request; pre-registered 2026-12-07, before any P17 or competitor score)

- **Series:** P17 HQ run natively through gpurun (production `Acuity.fx` `622da3e9…`, S 0.2–3.2 and 4.0), P16 HQ (mirror, `P15 HQ` rows), ReShade CAS, LumaSharpen and AdaptiveSharpen (pinned upstream shaders, native D3D11, the grids in `v2_sets.set_cmp`). Set `cmp`, the 12 framework-v2 sets, `_ng_eval` with `NG_DISTS=1 NG_CHUNK=4` → `claude_v2_cmp_<set>.json`; temporal line `_v2_temporal.py` → `claude_v2_temporal_cmp.json`.
- **Read-out:** the v2 matched-intensity procedure (per set, each series interpolated to g_mid 1.15 / 1.25 and g_grad 1.15 / 1.25): LPIPS and DISTS relative to P17, pooled over the 12 sets (mean of per-set relative values) and per set; artefacts oor and g_hf, detail RMSE; temporal amplification at matched g_mid. A competitor that cannot reach a matched intensity on a set is reported as "does not reach", not extrapolated.
- **Claims allowed:** "P17 better than X" at an operating point only if both pooled LPIPS and pooled DISTS are lower and the majority of sets agree; otherwise "mixed" with the sets named. This is a descriptive benchmark: no promotion depends on it.
- **Temporal line result (run in P19, 2026-12-08):** see P19_RESEARCH.md "Competitor temporal line" (`claude_v2_temporal_cmp.json`, `claude_p19_cmp_still.json`).
