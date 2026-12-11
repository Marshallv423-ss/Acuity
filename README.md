# Acuity for ReShade

Acuity restores detail in soft images using the local shape of the luminance signal. It has three tiers, chosen with a preprocessor definition:

- **HQ (default):** pools slope evidence over 21 texels and restores the most.
- **Fast:** uses a separately fitted 13-texel model.
- **Lite:** a 5-texel kernel plus the mid-band boost on sharp-reading regions; the cheapest tier.

All three use a smooth limit to the local range. HQ and Fast add a soft-peak allowance that opens only on genuine thin lines and dots, so edges stay free of halos. The correction is a pure luminance shift, limited so that each pixel stays inside the RGB cube, so hue and saturation (R−Y, B−Y) are not changed and no chromatic fringes appear. The one exception is HQ's SDR chroma term (P17, below): in soft-reading regions it sharpens the colour differences too, limited to their own 3×3 range.

By default (`ACUITY_ADAPTIVE=1`) every tier measures a **noise floor** for each 64-pixel region, from the quietest 8×8 block's pixel-scale checker energy, and raises the grain threshold to it. Flat noise is then not amplified. HQ and Fast also measure each region's **softness**:
- In soft regions (blur, plain upscaling), they restore at the pixel scale and open the soft-peak allowance for thin lines and dots.
- In regions that read as already sharp, such as DLSS/XeSS/TAA output, they switch to a **mid-band boost** (luma minus a 5×5 blur), limited to the local range, ignoring grain below 3× the noise floor and reduced on pixel-scale patterns by Fine-pattern protection. This puts the gain at the frequencies where a native render actually has more detail, rather than near the pixel scale, where upscaler output is mostly aliasing and reconstruction noise. On real XeSS and frame-generation test clips, the default strength gives about the sharpening intensity that P8 (two versions back) needed Strength 2.4 for (measured offline; in-game confirmation pending).

**Restoration strength is applied as set.**

**Edge-directed terms (HQ, P17; compute and temporal paths since P18).** With regional adaptation on, HQ runs one extra full-resolution pass that measures the local edge direction. Four terms use it:
- The mid-band boost is averaged along the edge, so noise along an edge cancels instead of being sharpened.
- One shock-filter step pulls coherent edges toward the local 3×3 maximum or minimum, which steepens them without overshoot.
- At Strength above 1.2, pixel-scale detail is also smoothed along edges, except in very soft regions.
- On SDR only, a small colour-difference term sharpens soft-reading regions.

At matched sharpening intensity on 12 image sets, P17 has about 1% lower LPIPS and 2% lower DISTS than P16 at default intensity, and 2% / 4% lower at strong settings. Overshoot and temporal error do not increase. The difference is small: still frames look the same side by side at 2× zoom. HQ costs about twice as much as before. `ACUITY_TANGENT=0` gives P16 exactly, at its cost. Details: [P17 record](bench/research/P17_RESEARCH.md).

Since P18 these terms also run with `ACUITY_COMPUTE=1` and `ACUITY_TEMPORAL=1` (before, those paths fell back to P16's HQ). The compute path gives the pixel path's output (within 0.06 of an 8-bit code, the same as before), and the history now stabilises the full correction; chroma stays spatial. On TAAU game sequences the temporal mode keeps P17's spatial quality within 0.4% LPIPS while reducing frame-to-frame error amplification, and the correction trail at disocclusions is 30–50% lower than the previous temporal mode's (synthetic tests). Details: [P18 record](bench/research/P18_RESEARCH.md).

P19 reviewed P18's possible limitations by measurement and fixed three: in scRGB HDR the sharpening change is now a luminance gain, so saturated colours keep their hue (before, dark channels could be pushed below zero); the SDR colour-difference term now follows Grain protection and the noise floor like the luma correction; and the temporal mode's history check now covers every pixel the sharpening reads, so moving particles and thin lines no longer leave a short trail of old sharpening. Everything else was kept after testing; known limits are listed in the [weakness register](bench/research/WEAKNESSES.md). Details: [P19 record](bench/research/P19_RESEARCH.md).

P20 makes the temporal mode the default on renderers that support it (D3D11, D3D12, OpenGL 4.3+, Vulkan; D3D9/10 and Lite stay spatial). Its history now follows a correction that grows: after the camera stops, temporal upscalers keep resolving detail for about 15 frames, and P19's history briefly held the image up to 13% softer during that time. On TAAU game sequences P20's default adds 8–15% less still-camera shimmer than P19's default at the same sharpening level, with the same single-frame quality (LPIPS within ±0.2%), moving-camera segments are unchanged, and the mean correction trail in synthetic disocclusion and subpixel-pan tests is 32–47% lower than P19's temporal mode. Put the other way, for the same still-camera shimmer the temporal default allows about 40% more Strength, which on those segments gives 7–9% lower LPIPS (3 segments, wide spread; moving scenes −0.2%). Single frames are unchanged: the spatial paths give P19's output exactly. The default costs about 0.03 ms more at 1080p and 0.14 ms at 4K than P19's default (less in Performance Mode); `ACUITY_TEMPORAL=0` restores P19's default. HDR chroma, HUD detection from history, crossing-texture changes, a stronger high-Strength limiter and tile-matched motion compensation were tested and not adopted. Details: [P20 record](bench/research/P20_RESEARCH.md).

P22 (scRGB only) restores highlights above 80 nits as fully as HDR10 does; see `ACUITY_SCRGB_TAIL` below.

P21 caps the thin-line allowance by what the line's own profile supports (HQ). Acuity lets a soft thin line or dot rise slightly past its neighbourhood so it can be restored; P21 estimates the blur width from the pixel's 1 px and 2 px neighbours and allows only as much as a sharp version of that line would need. Blurred lines keep their restoration; isolated bright or dark specks (noise spikes, sparkles) get almost none. The effect is selective and small: on eight image sets the error against the sharp reference and the overshoot past the reference are equal or lower on all eight, photographs improve by about 0.1–0.2% LPIPS, game content is unchanged within ±0.03%, and specks are amplified about 25% less at high Strength. HUD, temporal and HDR output are unchanged. The default temporal path costs about 0.003 ms more at 1080p and up to 0.006 ms at 4K; `ACUITY_PEAK_CEILING=0` restores P20's output exactly. Details: [P21 record](bench/research/P21_RESEARCH.md).

`ACUITY_ADAPTIVE=2` also scales the strength by regional **softness**, from ×0.5 (already sharp) to ×2 (heavily blurred). This mode matches reference images best on the benchmarks below. On game upscaler output (DLSS, XeSS) it reads the image as sharp and roughly halves the strength, which the native-resolution reference confirms is the most faithful setting. If you want visibly crisper output than native, use mode 1.

On the held-out BSDS500 test (48 images × 23 degradations, run once on the frozen shader), the previous version (P8; the split has since been retired, so the current version was not scored on it) scored 0.695 for HQ overall (lower is better). Fast scores 0.703 and Lite 0.728. Every competitor scores worse: LumaSharpen 0.762, RCAS with denoise 0.772, the original Acuity 0.778, AMD CAS 0.805. Acuity adds no colour error in any test family; every competitor does.

Compared with the original Acuity:
- **Detail error is much lower:** already-sharp images 10.0 vs 24.5, blurred 23.9 vs 26.3, aliased 41.7 vs 45.6.
- **At default settings the original scores better on LPIPS**, because it sharpens harder.
- **At equal sharpening strength**, HQ beats it on both measures for sharp, blurred, upscaled and noisy images. The exception is LPIPS on aliased content, where Lite matches the original.

Noise amplification is 1.03× (fixed strength 1.09×). Mode 2 scored 0.683 on its own test run, because it changes already-sharp images less, but it gives very mild softness less correction.

In 60 FPS motion tests on the held-out test split (11 scenarios), default HQ has the least motion-compensated frame-to-frame error of all methods: 17.0, or 16.5 with history. Fixed strength scores 17.5, LumaSharpen 18.2, RCAS 18.6, AMD CAS 19.0, and the original Acuity 19.1 (17.7 with history). HQ also flickers least. The original has slightly better per-frame LPIPS (0.041 vs 0.043) because it sharpens harder. Lite at fixed strength costs about the same as RCAS (0.058 ms at 4K) and 0.168 ms at its default (noise floor and mid-band boost).

**Real game renders, at matched sharpening intensity.** These numbers come from a held-out test of 19 clips, run once on the frozen shader: XeSS, path-traced, and NVIDIA frame generation, each scored against native or reference frames. Intensity is the mid-band (0.1–0.3 cycles/px) gain.
- **Against earlier versions:** at default, HQ (P10) sharpens about as visibly as P8 at Strength 2.4. On XeSS it has much less error (detail 12.7 vs 18.0, LPIPS 0.039 vs 0.070) and less overshoot. On noisy path-traced frames, P8 could not exceed 1.05× even at Strength 4. P10 is also better than P9 on all three families at equal intensity.
- **Lite (P11):** Lite now has the mid-band boost too. At default on XeSS it reaches g 1.12 (P10 Lite 1.09) with less error (detail 12.6 vs 13.2, LPIPS 0.0365 vs 0.0371), and on path-traced noise it has the lowest error of all sharpeners tested (LPIPS 0.156).
- **Against competitors:** CAS, RCAS, NIS, LumaSharpen, AdaptiveSharpen and the original Acuity all score worse at the same intensity. A plain unsharp mask (σ 1) is better on XeSS and frame-generation test clips at the same intensity (LPIPS about 0.039 vs 0.046 for Acuity at g 1.18 on XeSS), though it overshoots more and Acuity is better on the validation clips. Acuity is best by far on path-traced noise.
- **Against the input:** every sharpener moves these near-native frames away from the reference. Results depend on the content; see the [weakness register](bench/research/WEAKNESSES.md).
- **FSR 4 (independent data, run once):** on Forza Horizon 6 frames (AMD FSR 4.1.1 output scored against native TAA), HQ at default reaches the intensity P8 only reached at Strength 4 (g 1.21), with far less error (LPIPS 0.145 vs 0.192, detail 15.3 vs 20.8). It is the only sharpener tested that improved LPIPS over the FSR input at visible intensity, and it beat the unsharp mask, CAS, RCAS, NIS, LumaSharpen and AdaptiveSharpen at the same intensity. The reference is native TAA, not a perfect ground truth.
- **DLSS (independent captures, run once):** on Dawnwalker at 1440p, DLSS Balanced is already close to native DLAA, so any sharpening moves away from native. At the same intensity Acuity stays closest: at g 1.10 LPIPS 0.063 vs 0.086 for P8 (which cannot go past g 1.12), with less noise gain and overshoot than every competitor. A plain unsharp mask has slightly lower detail error at stronger settings.
- **In game:** in Dawnwalker (DLSS) the default already sharpens more than P8 did at Strength 4. The user reported the sharpening "clearly visible" at the Upscaled (50–58%) preset, with no foliage shimmer in motion.

On already-sharp photographs the default now sharpens visibly too (on purpose).

The main remaining limitation is high-frequency texture near the pixel scale. On blurred gratings Acuity restores less amplitude than CAS or RCAS, because it cannot tell such detail from aliasing in a single frame. Every single-frame cue tested trades one for the other, and so does a temporal cue even with perfect motion ([research log, phase 7](bench/research/README.md)). The regional soft-peak gate adds to this: a blurred grating at 0.26 cycles per pixel reads as sharp, so HQ no longer restores it (0.44 of true amplitude, the same as the input), in exchange for much less overshoot on sharp content. If you know your image is soft, lower Fine-pattern protection to recover more of it. [Results](bench/research/RESULTS_CLAUDE.md) · [Status and open issues](bench/research/STATUS.md)

## Install

Copy [Acuity.fx](Acuity.fx) into a configured ReShade effect directory, reload effects and enable **Acuity Sharpen**. Place it after anti-aliasing, upscaling and tone mapping, and before optional film grain. If an existing ReShade profile loads previous Acuity settings, reset the effect to its defaults.

## Settings

Start with **Custom**, **Restoration strength 0.80** and **Fine-pattern protection 0.73**.
- **Restoration strength** scales the correction (0–4). It is applied as set by default; with `ACUITY_ADAPTIVE=2` it is further multiplied by the regional softness factor (0.5–2).
- **Fine-pattern protection** reduces gain on pixel-scale curvature.
- **Grain protection:** raise it if noise becomes pronounced.
- **Advanced:** extra contrast allowance, a minimum correction allowance and five debug views: the correction, the restoration confidence, the regional softness gate (white where a region reads soft and gets pixel-scale restoration, black where it reads sharp and gets the mid-band boost), the regional noise floor (white = 8 codes) and the limiter attenuation (white where the local range limit removes the correction).

| Preset | Strength | Fine-pattern protection | Extra contrast allowance |
|---|---:|---:|---:|
| Mild softness | 0.55 | 0.62 | 0 |
| Heavy softness | 1.85 | 0.82 | 0 |
| Upscaled (67–77%) | 0.90 | 0.73 | 0.025 |
| Upscaled (50–58%) | 1.45 | 0.73 | 0.012 |
| Noisy image | 0.80 | 0.62 | 0 |

Use the scale presets as starting points for soft upscaling. For a very light touch, use HQ at strength 0.4 or Lite at 0.5. At those settings the fixed-strength version changes already-sharp images less than RCAS or half-strength CAS, and still restores more in every tested family. On game upscaler output, Strength 0.8 measured about as strong as the previous version at 2.4, and 1.6 at least as strong as the previous version at 4 (offline; in-game confirmation pending). Adaptive-shading artifacts scored best unfiltered with every method. For heavily aliased games, prefer Lite (`ACUITY_FAST=2`).

| ReShade preprocessor definition | Effect |
|---|---|
| `ACUITY_FAST=0` | HQ, the 21-texel estimator. This is the default. |
| `ACUITY_FAST=1` | Fast, the 13-texel estimator. |
| `ACUITY_FAST=2` | Lite, the 5-texel kernel. The sliders map onto its scale, so the defaults correspond to strength 0.75 and protection 0.90. No temporal path. |
| `ACUITY_ADAPTIVE=1` | Regional noise floor and regional softness in every tier: the mid-band boost on sharp-reading regions, and for HQ/Fast the soft-peak gate. Three small passes. Strength is applied as set. This is the default. `2` also scales strength by regional softness (most faithful to reference images at equal Strength, because it lowers the strength on sharp-reading content; weaker on game upscaler output, and its perceived intensity varies about 3.5× more across content than mode 1, which it trails on 6 of 8 sets at matched intensity, P21 M2). `0` gives the previous version's fixed-strength pixel-scale restoration with no extra passes and no mid-band boost, about 0.09 ms cheaper at 4K for HQ and 0.11 ms for Lite. |
| `ACUITY_TANGENT=0` | HQ only: turns off the edge-directed terms (P17) and, with `ACUITY_PEAK_CEILING=0`, gives P16's HQ output exactly (SDR, HDR10, HLG; scRGB uses P19's colour-preserving apply) on the pixel and compute paths (the temporal path adds P20's history rule), one pass and about 0.08 ms (1080p) to 0.4 ms (4K) cheaper. Default `1`. It has no effect on Fast, Lite or `ACUITY_ADAPTIVE=0`, which run without these terms. |
| `ACUITY_PEAK_CEILING=0` | HQ only: turns off P21's supported-peak ceiling and gives P20's output exactly. Default `1`. No effect on Fast or Lite. |
| `ACUITY_SCRGB_TAIL=0` | scRGB only: turns off P22's logarithmic working-luma tail above 80 nits and gives P21's output exactly. Default `1`. With it, highlights above about 500 nits are restored like HDR10 instead of about half as much; costs up to +7–14% in scRGB when most of the frame is above 80 nits. |
| `ACUITY_LITE_FAST_BAND=1` | Lite only, opt-in: a 4-fetch mid-band kernel instead of the 8-fetch one. Lite default is about 15% faster (4K 0.168 → 0.141 ms), at slightly lower accuracy on sharp content (+0.001 to +0.003 LPIPS at matched intensity on the validation sets). Default `0`. |
| `ACUITY_TEMPORAL=0` | Spatial only (the default up to P19). The default `1` (since P20) enables correction history on D3D11, D3D12, OpenGL 4.3+ and Vulkan, through a shared-memory compute pass and two full-resolution 32-bit history textures (about 16 MiB at 1080p, 64 MiB at 4K); D3D9, D3D10 and Lite ignore it and run spatially. |

**HUD and text.** Acuity cannot tell a HUD from the scene in a single frame. Its range limiter keeps text free of halos, but HUD edges are sharpened like scene edges (about as much as USM at the same scene intensity; measured in `bench/_w1_hud.py`). To leave a fixed HUD untouched, use a mask effect such as `UIMask.fx` from the standard reshade-shaders repository around Acuity, with a mask image made for the game.

With history enabled (the default where supported), the **Temporal stabilization** slider starts at **0.65**; 0 gives the spatial result through the compute path, 1.0 stabilises a still camera about 2 points more. Renderers without compute support use the spatial path.

## GPU timing

Complete technique times on an RTX 5070, measured with D3D11 GPU timestamps on RGBA8 SDR. The competitors in the table were timed in the same session.

| Mode | 1080p | 4K |
|---|---:|---:|
| Lite (default / fixed / mode 2) | 0.046 / 0.014 / 0.046 ms | 0.168 / 0.058 / 0.168 ms |
| Fast (default / fixed / mode 2) | 0.062 / 0.037 / 0.062 ms | 0.235 / 0.152 / 0.235 ms |
| **HQ default, P17** (P16 in the same run) | **0.158 ms** (0.078) | **0.725 ms** (0.301) |
| HQ default, compute / temporal, P18 (P16 in the same run) | 0.160 / 0.177 ms (0.079 / 0.097) | 0.725 / 0.795 ms (0.366 / 0.459) |
| HQ default, pixel / compute / temporal, P19 (P18 in the same run) | 0.150 / 0.158 / 0.187 ms (0.150 / 0.158 / 0.174) | 0.673 / 0.724 / 0.838 ms (0.671 / 0.718 / 0.787) |
| **HQ default, pixel / compute / temporal, P20** (P19 in the same run; P20's default is temporal) | 0.158 / 0.166 / **0.187 ms** (0.158 / 0.165 / 0.195) | 0.693 / 0.740 / **0.834 ms** (0.694 / 0.736 / 0.865) |
| **HQ default, temporal, P21** (P20 in the same run; sharp / soft content) | **0.202 / 0.229 ms** (0.199 / 0.226) | **0.834 / 0.936 ms** (0.834 / 0.930) |
| HQ with `ACUITY_TANGENT=0` (default / fixed / mode 2) | 0.072 / 0.047 / 0.073 ms | 0.277 / 0.191 / 0.278 ms |
| *P11 HQ / Fast / Lite default (before the P12 optimization; same output)* | *0.077 / 0.067 / 0.046 ms* | *0.293 / 0.255 / 0.171 ms* |
| *P10 Lite default (before the Lite mid-band boost)* | *0.030 ms* | *0.098 ms* |
| *P8 (before the mid-band boost): HQ / Fast default* | *0.067 / 0.057 ms* | *0.255 / 0.212 ms* |
| *RCAS (no denoise / denoise)* | *0.015 / 0.018 ms* | *0.062 / 0.075 ms* |
| *AMD CAS / original Acuity* | *0.020 / 0.025 ms* | *0.081 / 0.101 ms* |
| *LumaSharpen / ReShade CAS / NIS / AdaptiveSharpen* | *0.019 / 0.027 / 0.029 / 0.135 ms* | *0.077 / 0.111 / 0.118 / 0.571 ms* |

The P19 row ([P19 timing](bench/research/claude_timing_p19final.json)) is the median of 11 runs interleaved with P18 in normal mode; the temporal path is 7–9% slower than P18 because of the wider history check. In Performance Mode ([timing](bench/research/claude_timing_p19final_perf.json)) the temporal path costs the same as P18 and the 4K pixel path is 1.6–4.2% slower across four runs. The P17 row is the median of 11 interleaved runs against P16 ([P17 timing](bench/research/claude_timing_p17.json); 1440p 0.288 vs 0.134 ms). HQ fixed strength, Fast and Lite are unchanged in P17. The other rows: median of 9 interleaved runs ([timing samples](bench/research/claude_timing_p12_modes.json); the P8 row is from [the P10 session](bench/research/claude_timing_p10_modes.json)). The mid-band term is skipped where a region reads as soft, so its cost depends on content. At 4K, the three statistics passes cost about 0.03 ms in every tier, and Lite's regional read and mid-band term about 0.08 ms on the timing photograph ([breakdown](bench/research/claude_timing_breakdown_o1.json)). In-game on D3D12 at 1440p, ReShade reported 0.170 ms for the previous version's HQ default (0.108 ms in the restore pass). The P18 compute/temporal row is the median of 11 interleaved runs ([P18 timing](bench/research/claude_timing_p18.json); 1440p 0.283 / 0.334 ms); the P18 pixel path is P17's (0.153 / 0.679 ms in that run).

Runtime was measured on D3D11. Compilation was checked with ReShade's compiler for D3D9, D3D10, D3D11, D3D12, OpenGL and Vulkan. The shader handles SDR, scRGB, PQ and HLG. GPU parity checks cover border pixels, alpha, gamut, frame gaps and setting changes. [GPU validation](bench/research/claude_gpu_validation.json) · [Compilation matrix](bench/research/claude_compile.json)

## Evaluation

- [Current results](bench/research/RESULTS_CLAUDE.md)
- [Codex's frozen evaluation](bench/research/RESULTS.md)
- [Full-resolution comparisons and crops](bench/research/figures)
- [Quality vs GPU cost frontier](bench/research/figures_p5/frontier.png) and [adaptive vs fixed vs competitor crops](bench/research/figures_p5)
- [Temporal comparisons](bench/research/motion)
- [Algorithm](bench/research/METHOD.md)
- [Reproduction instructions](bench/research/REPRODUCE.md)
- [Research log](bench/research/README.md)

Earlier versions are archived for reproducible comparisons: the [original effect](bench/reference/AcuityOriginal.fx) and [Codex's frozen candidate](bench/reference/AcuityCandidate.fx). Version history: [CHANGELOG.md](CHANGELOG.md).

## Repository safeguards

Datasets, upstream checkouts (`bench/ext/`), binaries and generated GPU buffers are not tracked; see [.gitignore](.gitignore) and [REPRODUCE.md](bench/research/REPRODUCE.md) for setup. `python tools/repo_audit.py` reports tracked and history size, files over 10 MiB, files of 100 MiB or more, likely secrets, generated artifacts and tracked files that match ignore rules (`--deep` also counts unreachable local objects). It never passes file lists on the git command line, so commits of any size work on Windows; `python tools/test_repo_audit.py` runs its regression tests in throwaway repositories.

The same checks run as Git hooks from [.githooks](.githooks). Enable them once per clone; this works with GitHub Desktop, which runs the hooks through its bundled Git and needs Python on `PATH`:

```powershell
git config core.hooksPath .githooks
```

The pre-commit hook checks the staged files. The pre-push hook checks every object a push would publish. Either one stops the operation on a blocking finding.
