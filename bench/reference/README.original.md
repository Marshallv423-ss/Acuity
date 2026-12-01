# Acuity — perceptual, halo-free deblur sharpening for ReShade

`Acuity.fx` is a single-pass ReShade sharpener. It restores the detail that TAA, upscaling and soft post-processing remove, and it is designed to hold up in motion:

- edges get steeper with no halos,
- pixel-scale texture is restored without amplifying grain or aliasing shimmer,
- chroma is untouched.

On held-out and unseen test images it beats CAS, RCAS, NIS, AdaptiveSharpen and LumaSharpen on perceptual error (LPIPS), and it flickers less and amplifies noise less than any of them at comparable sharpening.

Its default is the best all-round setting. Its presets beat the best competitor setting in 9 of 10 scenario/dataset comparisons, even though those competitor settings were tuned on the test images themselves. The 10th loss is to an NIS setting that has 3.7× the halos and 2× the flicker.

It costs less than CAS as usually shipped in ReShade.

## Install

1. Copy `Acuity.fx` into your ReShade `Shaders` folder.
2. Enable **Acuity Sharpen**. Place it late in the chain: after AA, upscaling and tone mapping, and before film grain, overlays and dithering.
3. Disable other sharpeners, including in-game sharpening, so you don't stack them.

## Settings

| Setting | Default | What it does |
|---|---|---|
| Preset | Custom | Tuned settings for common sources, listed below. Custom uses the sliders. |
| Strength | 1.0 | Amount of detail restoration. 1.0 suits typical native-res TAA. Use 1.5–2.5 for heavy TAA blur or upscaled output. |
| Shimmer protection | 0.90 | Holds back sharpening of checkerboard-frequency content (aliasing, grain, dithering, specular sparkle), which is what flickers in motion. Lower it for maximum pixel-level texture on very stable images. |
| Grain rejection | 0 (off) | Ignores structure whose Sobel gradient is weaker than this, such as film grain, dithering and noise. Use 0.02–0.05 for grainy images. Costs nothing when off. |
| Edge overshoot (Advanced) | 0.015 | Allowed overshoot past the local min/max, as a fraction of local contrast. 0 means no halos at all. |
| Overshoot floor (Advanced) | 0 (off) | Absolute overshoot allowance. It lets fine texture peaks and thin lines regain their contrast on soft images, at the cost of slight halos. |
| Debug view (Advanced) | Off | Shows the applied luma delta (grey = unchanged). |
| `ACUITY_FAST` (preprocessor) | 0 | 1 selects a 9-tap kernel fitted separately: ~22% cheaper, quality within ~1%. |

**Presets.** These were selected on training images only, under artifact limits of edge overshoot ≤ 10% and flicker ≤ 20, and then validated on held-out data (see Results).

| Preset | Use for | Strength / protection / overshoot / floor / grain |
|---|---|---|
| Mild softness – maximum detail | light TAA softness, mostly static scenes | 0.50 / 0.60 / 0.25 / 0.04 / 0 |
| Heavy TAA blur | very soft TAA, motion blur residue | 1.50 / 0.90 / 0.05 / 0.01 / 0 |
| Upscaled (67–77%) | games rendered at ~67–77% scale with simple upscaling | 0.75 / 0.60 / 0.10 / 0.02 / 0 |
| Upscaled (50%) | 50% render scale | 2.00 / 0.90 / 0.05 / 0 / 0.02 |
| Film grain / noisy image | grain, dithering, noisy lighting | 0.50 / 0.30 / 0.05 / 0.04 / 0.05 |

The shader supports SDR, scRGB and HDR10 (PQ/HLG) back buffers automatically via `BUFFER_COLOR_SPACE`. It runs on D3D9 through D3D12, OpenGL and Vulkan.

## How it works

Everything runs per pixel in one pass, on luma only, using 13 integer texel loads (9 with `ACUITY_FAST`):

1. **Restoration kernel.** A 5×5-support deconvolution kernel built from centre, cross, diagonal and distance-2 axial taps. The weights were fitted by gradient descent to minimise LPIPS against ground truth across several degradations: TAA-like Gaussian blur, bilinear and bicubic upscales, noisy blur, and already-sharp input. A temporal-flicker penalty was part of the fit.
2. **Nyquist detector.** `|c − mean(cross)| / localRange` is the share of the local contrast carried by pixel-scale (checkerboard) detail. When it is high, the content is grain, aliasing or dithering, and the gain is reduced. This single ratio accounts for most of the temporal stability.
3. **Range limiter.** The result is held inside the local 3×3 min/max (plus a small allowance) with a smooth p=4 knee. This allows a strong kernel without bright or dark rings.
4. **Luma delta to RGB.** The sharpened luma delta is added to RGB, so chroma is never changed and there is no colour fringing or chroma-noise boost. On scRGB the filter runs on gamma-2-encoded luminance; darkening scales by luminance ratio and brightening adds neutral luminance.

**Considered and rejected after measurement:**
- contrast-adaptive gain taper
- luminance-dependent gain
- local-range and Sobel noise gates as part of the default (they trade microdetail for noise robustness and leave mean LPIPS unchanged); the Sobel gate ships as the optional Grain rejection control
- Hessian-anisotropy line exemption
- tangential (along-edge) curvature suppression
- per-channel sharpening (+0.8% LPIPS for ~3× the ALU)
- a wider limiter range
- linear-light processing

None improved held-out mean LPIPS by more than ~1%, and none justified its cost.

## Results

Ground truth is the source image downscaled 2× (crisp, native-like). Each method sees six degraded versions:

- `blur0.6` and `blur0.9`: Gaussian σ = 0.6 and 0.9 px (TAA-like)
- `up67`: 67% render scale, bilinear upscale
- `up50`: 50% render scale, bicubic upscale
- `noise`: σ = 0.7 blur plus grain
- `sharp`: no degradation (measures harm)

Everything is 8-bit quantized.

Metric definitions:
- **mean LPIPS** (AlexNet): averaged over the six sets.
- **flicker**: excess frame-to-frame change against a clean reference over a sub-pixel camera pan of a deliberately aliased render.
- **noise gain**: output σ divided by input σ on flat grain.
- **edge width / overshoot**: 10–90% rise distance and overshoot of a σ = 0.7 slanted edge.

Lower is better for all of them.

Kodak results use only the 12 odd-index images; no fitting was done on them. Urban100 (24 images) was never used during development.

| Method (setting) | Kodak LPIPS | Urban100 LPIPS | flicker (K / U) | noise gain | edge width / overshoot | harm on sharp input (LPIPS, K) |
|---|---|---|---|---|---|---|
| **Acuity 1.0 (default)** | **0.0728** | **0.0590** | 16.1 / 16.2 | **1.25** | **0.77 px / 0.9%** | 0.042 |
| Acuity 1.0, `ACUITY_FAST` | 0.0737 | 0.0591 | 16.0 / 16.1 | 1.26 | 0.75 px / 1.0% | 0.040 |
| Acuity 0.75 | 0.0793 | 0.0623 | 14.6 / 14.6 | 1.20 | 0.89 px / 0.7% | 0.030 |
| NIS 0.5 (default and its best) | 0.0897 | 0.0689 | 24.9 / 21.8 | 1.66 | 0.75 px / 0.9% | 0.136 |
| RCAS + denoise, 0 stops (best) | 0.0908 | 0.0781 | 16.8 / 15.1 | 2.32 | 1.72 px / 9.6% | 0.075 |
| RCAS 0.2 stops (FSR default) | 0.0998 | 0.0803 | 19.2 / 16.6 | 3.03 | 1.76 px / 9.2% | 0.112 |
| LumaSharpen 1.5 (best) | 0.0943 | 0.0762 | 15.2 / 14.7 | 2.11 | 1.55 px / 9.8% | 0.064 |
| AdaptiveSharpen 1.0 (default) | 0.0992 | 0.0752 | 16.7 / 15.7 | 1.89 | 1.16 px / 7.2% | 0.084 |
| CAS.fx default | 0.1030 | 0.0887 | 14.3 / 13.3 | 1.92 | 1.84 px / 2.6% | 0.036 |
| No sharpening | 0.1383 | 0.1174 | 10.1 / 10.2 | 1.00 | 2.12 px / 0% | 0 |

Per-degradation tables and more settings are in [bench/final_results.md](bench/final_results.md).

**At matched stability, Acuity restores more.** Acuity's strength curve gives lower mean LPIPS than every competitor setting tested at equal flicker (interpolating between Acuity strengths). For example:
- Kodak: Acuity 1.0 scores 0.0728 at flicker 16.1, versus RCAS+denoise 0.0908 at 16.8 (−20%).
- Urban100: Acuity 1.0 scores 0.0590 at flicker 16.2, versus NIS 0.0689 at 21.8 (−14%).

At matched LPIPS it flickers far less: Acuity 0.5 scores 0.0915 / 12.9 versus NIS 0.5 at 0.0897 / 24.9.

**Per scenario, the presets beat competitors tuned on the test data.** A single default can't be optimal for every source, and at its default Acuity loses some individual sets to a competitor setting chosen specifically for that set. The presets close those gaps.

They were chosen on Kodak training images only, under artifact limits of edge overshoot ≤ 10% and flicker ≤ 20. Each is compared below with the best of 37 competitor settings, picked directly on the test images:

| Preset | Kodak: Acuity / best competitor | Urban100: Acuity / best competitor | overshoot / flicker / noise gain |
|---|---|---|---|
| Mild softness | 0.0079 / 0.0168 LumaSharpen 1.5 (**+53%**) | 0.0065 / 0.0167 USM 1.0 (**+61%**) | 7.1% / 17.4 / 1.88 |
| Heavy TAA blur | 0.0819 / 0.0869 NIS 1.0 (**+6%**) | 0.0620 / 0.0589 NIS 1.0 (−5%) | 7.0% / 19.7 / 1.66 |
| Upscaled 67–77% | 0.0401 / 0.0503 CAS 1.0 (**+20%**) | 0.0362 / 0.0440 NIS 0.5 (**+18%**) | 10.0% / 18.9 / 2.04 |
| Upscaled 50% | 0.1065 / 0.1191 NIS 1.0 (**+11%**) | 0.0938 / 0.1074 NIS 1.0 (**+13%**) | 5.4% / 19.5 / 1.27 |
| Film grain / noisy | 0.0512 / 0.0515 NIS 0.5 (**+1%**) | 0.0319 / 0.0372 NIS 0.5 (**+14%**) | 9.9% / 16.5 / 1.17 |

The one loss, heavy blur on Urban100, is to NIS at 1.0. That setting has 26% edge overshoot and flicker of 38.1, against 7% and 19.7 for the preset. Without the artifact limits, an Acuity setting (Strength 2.0, overshoot 0.25) beats it there too: 0.0511 vs 0.0589, with less flicker (26.4).

The full preset table is at the end of [bench/final_results.md](bench/final_results.md).

**Other checks:**
- Smooth 8-bit gradients are left bit-identical even at Strength 3.0, so there's no banding amplification. RCAS changes 9.8% of those pixels.
- Visual crops show clean edges and natural texture on already-sharp content, where NIS and RCAS visibly add grit.

### GPU cost

RTX 5070, D3D11, one full-screen pass, median of 5 interleaved runs:

| Shader | 3840×2160 | 1920×1080 |
|---|---|---|
| Acuity, Custom/default (13 taps) | 0.102 ms | 0.025 ms |
| Acuity with a preset active (grain preset) | 0.111 ms | 0.027 ms |
| Acuity `ACUITY_FAST` (9 taps) | 0.080 ms | 0.020 ms |
| CAS, same `Load` path | 0.090 ms | 0.022 ms |
| CAS, ReShade-style point `Sample` | 0.118 ms | 0.029 ms |
| RCAS, `Load` path | 0.075 ms | 0.018 ms |

The pass is fetch-bound. Two choices kept it cheap:
- Using `tex2Dfetch` (integer `Load`) instead of point-sampled `tex2Doffset` made it 38% faster.
- Presets and grain rejection sit behind uniform `[branch]`es with select chains, so the Custom path costs nothing extra. An indexed constant-table version cost +8.5%.

## Validation

- **ReShade's own compiler.** ReShade's standalone compiler (`tools/fxc.cpp`, built from the ReShade source at `bench/build/reshadefxc.exe`) compiles `Acuity.fx` with no errors or warnings: 38 compiles covering both modes, SDR/scRGB/PQ, and every backend.
  - **D3D10–12:** DXBC SM5.
  - **D3D9:** HLSL SM3, compiled to ps_3_0/vs_3_0 exactly as ReShade's D3D9 runtime does it (with the `POSITION → VPOS` preamble). It uses 209 ps_3_0 slots (173 fast), within the 512 limit.
  - **OpenGL and Vulkan:** GLSL and SPIR-V.
- **End to end on the GPU.** Two paths were run in a D3D11 harness (`bench/gpu/gpurun.cpp`): the SM5 HLSL that ReShade's compiler generates from `Acuity.fx`, and the shader core extracted verbatim and compiled with D3DCompiler. Each was checked against the torch mirror (`bench/shader_ref.py`) over 120 cases and matches within 3.2e-6 (`bench/validate_all.py`). The cases cover:
  - both modes, all five presets, and the Grain rejection and Overshoot floor controls
  - extreme slider values and the debug view
  - odd image sizes (border clamping) and a flat field

  All quality numbers above come from that mirror.
- **HDR.** The scRGB path (float input, including a wide-gamut colour with a negative channel, unchanged to 1.8e-6) and the PQ path were run on the GPU.
- **Not tested:** a live game session with the ReShade runtime injected. Every stage up to that point (ReShade's parser, its code generation for each API, D3DCompile, GPU execution) was exercised directly.

## Reproduce

```powershell
cd bench
python run_baselines.py   # competitor sweeps (all images)
python optimize.py 1.5    # fit Acuity parameters (train split, flicker weight 1.5)
python final_eval.py      # held-out Kodak + Urban100 tables -> final_results.md
python presets2.py        # select presets on training images under artifact limits
python preset_report.py   # presets vs test-tuned competitors (appends to final_results.md) + GPU timing
python validate_all.py    # ReShade-compiled and extracted HLSL vs torch mirror on the GPU (build gpu\gpurun.exe with gpu\build.bat)
```

Requirements: Python 3.12, PyTorch with CUDA, `lpips`, Pillow, numpy. The datasets and the competitor reference sources (AMD CAS/FSR1, NVIDIA NIS, ReShade shaders) go under `bench/ext`. The competitor ports in `bench/methods.py` exist only for benchmarking and are not part of the shader.

License: MIT.
