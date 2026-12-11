# Acuity restoration method

## Local restoration

Acuity samples the current color buffer at integer pixel coordinates and replicates boundary pixels. The numerical reference uses the same coordinates, coefficients and limits. [Shader](../../Acuity.fx) · [Numerical reference](../candidate_ref.py)

For a luma triplet (l, c, r), let a = c − l and b = r − c. The slope overlap is `max(0, |a+b| − |a−b|)`. Adjacent slopes contribute when they have the same sign, with a contribution of twice their smaller magnitude. A step confined to one interval contributes zero. A broad monotonic transition contributes on adjacent intervals. Alternating slopes also contribute zero. The sum of the overlaps divided by `Σ(|a|+|b|)+ε` is the local blur cue. Genuine ramps and interpolation can also produce this cue.

Fast pools 10 horizontal and vertical triplets from 13 texels. HQ pools 18 from 21 texels; these are exactly the horizontal and vertical triplets centred on the nine texels of the 3×3 block. HQ evaluates the cue on green code values (perceptual luma for scRGB), because the ratio is scale-free; on validation this matched luma within 0.0005 LPIPS per family. Its overlap term is computed as `min(|a|,|b|)` for same-signed slopes, which is half of the expression above. Both build a correction from the center-to-neighbor differences, averaged over the inner axial cross N, diagonals D and outer axial cross F. The kernel is `K = kN·N + kD·D + kF·F`.

| Mode | kN | kD | kF |
|---|---:|---:|---:|
| HQ | 3.070841 | 0.654235 | −0.555077 |
| Fast | 2.820149 | 0.791350 | −0.546891 |

Each term is zero on a constant field. The negative outer coefficient shapes the response of the shorter bands. Gain rises with the normalized overlap, with a floor for useful residual correction. Fine-pattern protection attenuates gain as `|N|/(C+ε)` rises, where C is the local 3×3 luma span. Fast gates low-evidence corrections with a squared overlap response. With manual grain protection on, both modes further multiply the correction by `e²/(e²+g²)`, where e is an axial edge estimate and g is the grain threshold.

The positive and negative limits each start with the distance to the corresponding local extremum. Each allowance expands by a fraction of the local contrast and by a confidence-weighted fraction of |F|. That soft-peak term is gated: it opens only in proportion to how far the centre rises above both neighbours (for the upper limit) or dips below both neighbours (for the lower limit) along the horizontal, vertical or either diagonal pair, reaching full width at 0.3× the local contrast. Thin lines and dots pass this test; the plateau pixels beside an edge never do, so edges get no extra overshoot. With `ACUITY_ADAPTIVE` ≥ 1 (P8) the soft-peak term is also multiplied by `saturate(2m − 1)`, where m is the regional softness multiplier (below): it is closed in regions measured sharp (m ≤ 0.5) and fully open from m = 1. An already-resolved peak looks the same as an unresolved one locally (H9: the distance-2/distance-1 curvature ratio does not separate them), but the region around it does. In HQ since P21 (`ACUITY_PEAK_CEILING`, default 1) the soft-peak term is also capped by a blurred-thin-line model: on the axis profile across the peak (the one with the larger centre height h0 over the 2 px background), the 1 px height h1 gives q = h1/h0 = exp(−1/(2σ²)) for a Gaussian-blurred line of width σ, and a sharp render can raise the centre by at most h0(√(2π)σ − 1), so the allowance is min(allowance, |h0|·max(2.5066σ − 1, 0)). An isolated impulse (q ≈ 0) gets almost none; a blurred line keeps what its profile supports. Custom mode can also add an absolute allowance. For raw correction u and sign-selected allowance M, the spatial correction is `Δ = u/(1+(u/M)^4)^(1/4)`. Small corrections stay nearly linear. The confidence term can restore soft peaks clipped by a strict extrema limit. Texture and aliasing can yield similar evidence.

## Regional noise floor and strength (ACUITY_ADAPTIVE)

The local confidence saturates at an overlap ratio of about 0.53. As a result, the fixed-strength gain ignored blur severity, changed already-sharp images and amplified noise. Small passes estimate noise and softness per region.

- **`ACUITY_ADAPTIVE=1` (default since P6):** every tier raises its grain threshold to the regional noise floor, and **Strength is used as set**, so the slider means the same on every image.
  - Every tier runs all three passes below (Lite since P11) and uses m only through the softness gate g = saturate(2m − 1): HQ and Fast gate the soft-peak allowance with it (P8), and every tier blends toward the band term where g < 1 (P9 HQ/Fast, P11 Lite).
  - Up to P10, Lite in mode 1 ran the Block and Cell passes only (R32F blocks holding the mean |checker|, R32F cells holding the noise floor).
- **`ACUITY_ADAPTIVE=2` (P5):** all three passes below. Strength is also multiplied by the regional softness m. This is the fidelity-calibrated mode: it scores best on the BSDS benchmark, but on game upscaler output m stays near 0.5, so it halves the user's Strength (in-game feedback, 2026-12-01).
- **`ACUITY_ADAPTIVE=0`:** fixed strength, no passes.

The steps below describe the three-pass statistics, used by every tier in modes 1 and 2.

1. **Block pass** (one RG32F texel per 8×8 block).
   - It samples four sites at distinct rows and columns, (x, y) = (1,0), (5,3), (2,4), (6,7).
   - For each site it sums the HQ overlap terms of the horizontal and vertical green-code triplets: Σmin(|a|,|b|) over same-signed slopes, and Σ(|a|+|b|).
   - Two `tex2DgatherG` calls fetch each site's plus pattern; scRGB uses five fetches of perceptual luma.
   - Sites outside the frame count zero.
   - The non-lattice pattern does not alias with periodic content. A stride-4 lattice did, and so does a 2-site pattern; 4 sites match the 8-site rook on validation.
   - The same two gathers also give two 2×2 quads per site. Their checker magnitudes |q00 − q01 − q10 + q11| (blind to constant and linear structure) are summed with a site count (RGBA32F).
2. **Cell pass** (one RG32F texel per 64×64 px cell = 8×8 blocks).
   - It forms the TV-weighted ratio R = 2Σoverlap/ΣTV, or the pivot 0.45 for nearly flat cells (ΣTV ≤ 1e-4).
   - It also forms the **noise floor**: the smallest per-block mean |checker| in the cell. The quietest block of a cell is dominated by noise, not structure.
3. **Scale pass** (cell size, RG32F). It takes the median of the 3×3 neighbouring cell ratios (border replicated), then m = clamp(1 + 4(R_med − 0.45), 0.5, 2.0). The noise floor passes through.
   - The median removes per-cell estimation noise, yet one outlier cell (a HUD element, a defocused patch) cannot move its neighbours.
4. **Main pass / compute pass.**
   - One hardware-bilinear fetch (CLAMP) between cell centres gives (m, noise floor) per pixel.
   - The pass uses strength × m and grain threshold √(g² + nf²), where g is the user's grain protection. HQ, Fast and Lite all apply the e²/(e²+threshold²) support.
   - The fetch adds a 1/1024-texel offset so that coordinate rounding cannot cross an 8-bit weight step.
   - The filter arithmetic itself is not bit-exact, about 0.2% of m on the tested GPU. The mirror uses exact bilinear weights, and the parity tolerance scales with the correction.

Edges dominate R through the TV weighting. Sharp content (and sharp overlays such as a HUD) gives R ≈ 0.3, which halves the correction. Moderate blur gives R ≈ 0.52 (×1.28), and severe blur or bilinear50 gives R ≈ 0.62–0.66 (×1.7–1.84). Cells are needed because a frame-global estimate is pulled toward "sharp" by a HUD ([hud_stress.py](../hud_stress.py)). The mapping (slope 4, pivot 0.45, limits 0.5/2.0) was chosen on BSDS train with a flat optimum. See [RESEARCH_PHASE3.md §5–6](RESEARCH_PHASE3.md). The noise floor gain (κ = 1) and the 3×3 median were selected on train/val (§6). The noise floor brings the maximum noise gain to about 1.01.

Measured cost (RTX 5070, D3D11, all three passes):
- 4K: HQ 0.218 → 0.281 ms (+0.063), Lite 0.062 → 0.103 ms
- 1080p: HQ 0.054 → 0.079 ms

Per-pass overhead dominates at low resolution. The first version (8 rook sites with 5 fetches each and a 4-fetch lookup) cost about +0.08 at 4K. Most of the cost was texture requests in the block pass, not bandwidth: a variant that read only memory-tile-aligned windows was slower.

## Band term (P9)

HQ and Fast in the regional modes (`ACUITY_ADAPTIVE` 1 and 2), and Lite since P11 (see below), blend the pixel-scale amount with a mid-band term, using the softness gate g = saturate(2m − 1) that also gates the soft-peak allowance:

amount = g · amount_pixel + (1 − g) · K · S · (1 − P·ν) · Y_hp · e² / (e² + t² + 8·nf²), with Y_hp = Y − B₅ₓ₅ ∗ Y

- B₅ₓ₅ is separable [q/2, q/2, 1 − 2q, q/2, q/2], q = 0.2 (variance 5q, σ = 1). Weights: centre 0.36, the 8 axis texels 0.06, the 16 others 0.01.
- K = 4 (P10). P is Fine-pattern protection (Stability) and ν the pixel term's Nyquist cue |near| / (span·freq), so the band shares the pixel term's protection factor. At the default P = 0.73 the band gain ranges over 0.27–1 × 4S. S includes mode 2's m scaling. P9 used K = 1.875 without the protection factor; that made the slider ineffective in band regions (noise gain fixed at 1.033) and was worse at matched intensity on real XeSS.
- e is the grain-support edge measure, t the grain threshold raised to the noise floor nf as before. The band's own threshold is √(t² + 8·nf²), i.e. 3·nf at Grain protection 0. At 1·nf the flat-noise gain was 1.128; at 3·nf it is 1.033 (P8 1.031), with XeSS mid-band gain 1.193 → 1.182.
- The P8 limiter (local 3×3 range, margin, gated peak allowance) applies to the blended amount, so edges keep P8's halo and overshoot behaviour.

Rationale (phase 9 audit on real upscaler output): P8's Nyquist protection keeps 0.29–0.35 of the raw correction everywhere and its confidence 0.3–0.8, so only ~21% of the raw correction reaches XeSS frames, mostly at edges. The spectral oracle (dist vs native reference, aligned to ≤ 0.05 px) shows reference/input amplitude 1.2–1.3 at 0.2–0.36 c/px with coherence 0.45–0.72, falling to 0.1–0.4 above 0.36. P8's transfer peaks at 1.4–1.5 near Nyquist, where coherence is lowest. The band term puts the gain at 0.1–0.3 c/px instead, with a strict range limit. On regions read as soft (g = 1) the output is exactly P8, which remains better on synthetic Gaussian blur and bilinear upscaling.

Implementation: the PS path reads the 16 off-axis texels as four bilinear fetches at (±1.5, ±1.5) (`AcuityBackBufferLinear`, exact where luma is linear in the code values; scRGB uses 12 point taps). The CS path reads them from shared luma. The term is skipped by a dynamic branch where g = 1.

## Edge-directed terms (P17, HQ; compute and temporal paths since P18)

HQ in the regional modes (`ACUITY_TANGENT=1`, default; pixel path since P17, compute and temporal paths since P18) adds one full-resolution pre-pass (RGBA16F) computed from each pixel's 5×5 luma window: the band term Y_hp, the pixel-scale detail term F, and the tangent frame of the structure tensor J = Σ w·∇Y∇Yᵀ over the 3×3 Sobel gradients with binomial weights [1, 2, 1]/4 (gradients beyond the border replicate the border texel). With eigenvalues λ₁ ≥ λ₂, coherence κ = ((λ₁ − λ₂)/(λ₁ + λ₂))², stored as κ·(cos 2a, sin 2a) of the normal angle a. The main pass then applies, where the softness gate g < 1:

1. **Tangent band:** Y_t = (1 − 2w)·Y_hp + w·(Y_hp(p + 3t) + Y_hp(p − 3t)), w = 0.33, t the unit tangent (bilinear taps); Y_b = clamp(lerp(Y_hp, Y_t, κ²), ±1.25|Y_hp|). Noise along an edge cancels; the cap stops energy concentrating onto a stroke (HUD glyphs).
2. **Shock step:** with B the binomial-3×3-blurred luma and Y_nn = ∇Bᵀ·H(B)·∇B its second derivative along the gradient (central differences), s = (3×3 max − Y) where Y_nn < 0, else (3×3 min − Y), clamped to ±1.25|Y_hp|; Y_b += 0.5·κ²·(s − Y_hp). One explicit step of an Osher–Rudin shock filter, only on coherent edges and inside the 3×3 range the limiter enforces anyway. The sign is stored as +2 on the frame length.
3. **Tangent detail:** F ← lerp(F, 0.6·F + 0.2·(F(p + 2t) + F(p − 2t)), κ⁴·fade(m)·ramp(S)), fade = clamp((1.6 − m)/0.4), ramp = clamp((S − 1.2)/0.8). It is off at Strength ≤ 1.2 and in very soft regions (spatial upscaling), where it removed genuine detail (SRGD check).
4. **Chroma (SDR):** with C = RGB − Y, ΔC = clamp(C + 0.5·S·σ·(C − B₅ₓ₅∗C), C's 3×3 range) − C, weighted by clamp((m − 1.0)/0.4), added after the luma correction (outside debug views). P19: σ = e²/(e² + t²) is the luma term's grain support, t = Grain protection raised to the regional noise floor, e = max over channels of (|C_e − C_w| + |C_s − C_n|)/4. It is the only term that changes chromaticity, and only in soft-reading regions; PQ, HLG and scRGB keep the pure luma shift.

The limiter, gates and band gain are unchanged, so the terms reshape the correction but not its allowed range. Selection and evidence: P17_RESEARCH.md (D7, D8, D10, S2, CB j5, "P17 decision"). Cost (RTX 5070, HQ default): +0.08 ms at 1080p, +0.42 ms at 4K, mostly the pre-pass's full-resolution write and reads.

On the compute path (P18) the compute pass applies terms 1–3 to the same tile values and pre-pass, so the correction it computes, and stores in history, is the pixel path's (within the 16-bit storage of the correction); term 4 is added in the apply pass, outside the history. Because terms 1–3 read up to 4 px away, the temporal match (below) also tests the 2 px axial neighbours with the P18 terms on. Record: P18_RESEARCH.md.

## Lite tier

`ACUITY_FAST=2` uses a 5-texel Laplacian `c − mean(N)` with the same Nyquist protection (`|lap|/(C+ε)` against 0.22) and the same smooth limit to the 5-texel range plus 1.5% of local contrast. There is no slope estimator. The shared sliders map onto its scale: strength × 0.9375 (kernel gain 3.75 × strength), protection + 0.17. SDR applies the luma shift additively; the HDR paths are shared with HQ and Fast. Lite has no history path.

Band term in Lite (P11): with `ACUITY_ADAPTIVE` ≥ 1, delta = g · delta_lite + (1 − g) · K · S′ · (1 − P′·ν_lite) · Y_hp · e² / (e² + t² + 9·nf²), before the same smooth range limit. K = 4 and Y_hp, g, e and nf are as in the HQ band term. S′ = strength × 0.9375 and P′ = protection + 0.17 are Lite's mapped sliders, and ν_lite is Lite's own Nyquist cue. In code the gain is (`_ACUITY_BAND_GAIN` / `_ACUITY_LITE_GAIN`) × settings.x. The band needs 8 extra fetches (4 axis texels at distance 2, 4 bilinear off-axis quadrants; scRGB uses 16 point taps), skipped where g = 1. A 4-fetch variant (centre 0.216, cross 0.12, quadrants 0.019; H17c) saved 0.026 ms at 4K but was 1–2% worse on detail RMSE on every real-render family.

## Color

- SDR computes Rec.709 code-value luma and adds the same shift to R, G and B, limited so that the pixel stays inside the RGB cube (`AcuityShift`, P7). The colour differences R−Y and B−Y are therefore unchanged. Up to P6, an out-of-cube target compressed the chroma vector toward it instead. That desaturated bright and dark saturated edges: chroma error on already-sharp images was 5.6 (HQ, val), against 0.005 now. It also scored worse on LPIPS and detail error in every family (`_gamut.py`, `_gamut2.py`).
- scRGB compresses nonnegative luminance to `sqrt(Y)/(1+sqrt(Y))` using linear Rec.709 weights. It inverts the companding and bounds the linear luminance change ΔY. Since P19 the change is applied as a gain g = clamp((Y + ΔY)/Y, 0, 2) on RGB plus max(Y + ΔY − g·Y, 0) added equally (P18 and earlier added ΔY to each channel, which pushed saturated colours below 0); finite negative input components are kept. The modern scRGB path sanitizes non-finite values.
- PQ and HLG use a BT.2020 code-value proxy for spatial decisions. The apply pass decodes the center pixel, derives corrected luminance using the corresponding transfer function, bounds a common linear RGB multiplier and re-encodes. The common multiplier preserves linear chromaticity.
- Alpha is forwarded from the current pixel in spatial, temporal and diagnostic modes.

The dispatch follows ReShade’s buffer color-space enum. [ReShade format definitions](https://github.com/crosire/reshade/blob/ebc5773aa55f01b7d483a3b3d36f21913a28511b/include/reshade_api_format.hpp) · [ITU-R BT.2100](https://www.itu.int/rec/R-REC-BT.2100) · [Microsoft scRGB guidance](https://learn.microsoft.com/windows/win32/direct3darticles/high-dynamic-range)

## Temporal correction (default since P20 where supported)

The original saved its correction in three passes. This version computes and saves the correction in one compute pass, then applies it to current color in one pixel pass. Each 16×16 workgroup loads its 20×20 neighbourhood once into shared memory, converts it to luma and cue once per texel, evaluates the horizontal and vertical slope terms once per texel and box-sums them over 3×3, which reproduces the 18-triplet estimator exactly. Spatial mode stays a single pixel pass, because the compute pass plus apply pass moves more than twice the memory for no net gain. Each frame reads one history texture and writes the other. A texel packs luma and signed correction into one 32-bit word. A 32-bit stamp per 16×16 block combines the frame number and effective settings. A missing or mismatched stamp invalidates history after first use, a skipped frame or a parameter change.

The largest luma change over the center and axial neighbors (distance 1; with the HQ edge-directed terms also distance 2 since P18, and the 1 px diagonals and distance 3 since P19) determines the match. For a strong match the previous correction contributes through `2^(−t/h)`, where t is the frame interval and `h = 70.77 ms × TemporalStability × match`. At the default and full match, the half-life is about 46 ms. A small contrast-dependent radius limits the correction change. The current spatial allowance provides a second bound. Since P20 a correction that grows with the same sign as the history is taken unblended (weight 0), so the history cannot hold the image softer while a temporal upscaler is still resolving detail; shrinking and sign-changing corrections are blended as above. In temporal mode with the HQ edge-directed terms the tile is 22×22 (3-texel apron), so every history-match sample comes from shared memory. Similar luma in two different neighborhoods can still let history through.

The technique needs typed storage access (D3D11+, OpenGL 4.3+, Vulkan); `ACUITY_TEMPORAL` defaults to 1 since P20, and D3D9/10 and Lite compile the spatial path. At 1080p, 1440p and 4K, the two full-resolution `R32U` textures plus tiled stamps account for **15.94, 28.35 and 63.78 MiB** of nominal storage. This calculation excludes driver padding and the host back buffer. Spatial modes allocate no full-resolution Acuity history. [GPU timestamps](gpu_timing.json)

## Model selection

Early fits converged toward a weak correction under the penalty for modifying clean inputs. A stronger perceptual term separated the pooled and sparse estimators on validation images. Independently tuned frequency bands and signed peak allowances gave too little benefit to keep. A lighter pooled model matched the extra signal-strength division within rounding and became HQ. The sparse model retained the low-evidence term and its own fit. [Experiment history](README.md) · [Final ablations](spatial_cycle3.json)

The selection loss weights LPIPS, gradient RMSE, luma RMSE and chroma RMSE at 0.53, 0.22, 0.18 and 0.07. Each metric is normalized by the corresponding degraded input error plus a fixed floor. The fidelity average weights blur, upscale, noise and aliasing at 0.31, 0.29, 0.31 and 0.09. A separate preservation term combines sharp-image LPIPS and gradient RMSE. The raw metrics accompany the composite. [Selection code](../select_settings.py)

## Evaluation protocol

BSDS500 source IDs are partitioned before degradation. The test sorts by a fixed SHA-256 key over source ID and evaluates 48 originals, 23 variants per original and 40 settings. Training and validation use different official splits. The original Acuity, two CAS implementations, RCAS, NIS, LumaSharpen and AdaptiveSharpen run their native GPU shaders. Configurations include defaults, training-selected operating points, objective texture-gain matches and family specialists. The report identifies reference-guided selection within the frozen shortlist as an oracle comparison. [Frozen protocol](evaluation_lock.json) · [Degradations](../restoration_data.py) · [Native baselines](../native_baselines.py)

Pixel metrics use an 8-pixel inset around native 256×256 crops. Luma and chroma errors, gradient RMSE and low-contrast detail error are measured separately. SSIM and MS-SSIM use luma. LPIPS and DISTS operate on RGB. Confidence intervals resample distinct sources with all their variants kept together. Analytic steps, sinusoids, ramps and seeded noise measure edge width, overshoot, undershoot, ringing, halo width, frequency response and noise gain. [Metric code](../restoration_metrics.py) · [Probe code](../restoration_probes.py)

Temporal clips have known synthetic motion, disocclusions, parameter changes, cuts and brightness jumps. Motion-compensated flicker compares frame-to-frame reconstruction error after warping and masking invalid regions. Trails and carryover measure correction attributable to history. CGVQD adds aligned references from rendered video pairs. [Motion code](../benchmark_motion.py) · [Rendered comparison code](../benchmark_rendered.py) · [CGVQD dataset](https://github.com/IntelLabs/cgvqm/releases/tag/cgvqd_v0.1.0)

## Limits and follow-up experiments

The 5×5 support can restore attenuated texture within its frequency range. Near-lost frequencies and motion-dependent reconstruction faults can yield the same measurements as blur or noise. The rendered evaluation includes both gains and regressions. It samples three XeSS scenes and two other rendering-distortion families. A separate rendered development set and fresh holdout would test whether additional alias evidence generalizes across engines.

Fast pans show little average benefit from temporal history. Motion vectors or a carefully validated correspondence estimate could help that case. The present shader takes only the color buffer as input. Tiling reads through shared memory is another candidate for reducing compute cost, subject to tests of occupancy and cache behavior on more hardware.

The measured runtime scope is D3D11 on one RTX 5070. The D3D10, D3D12, OpenGL and Vulkan coverage concerns compilation. The timing tests use SDR, and the HDR checks cover numerical output rather than hardware timings or game play. [Validation artifacts](candidate_gpu_validation.json) · [Compiler matrix](candidate_compile.json)
