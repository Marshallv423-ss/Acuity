# Acuity frozen evaluation

## Held-out BSDS500

The test contains 48 distinct source images and 23 input variants per source. All 40 settings were fixed before the test images were opened. Metrics use aligned native-resolution SDR crops with an 8-pixel inset. Four-group means give blur, upscale, noise and aliasing equal weight. The composite loss uses the development weights and separately penalizes changes to sharp images.

### Training-selected operating points

| Setting | Sharp LPIPS ↓ | Blur ↓ | Upscale ↓ | Noise ↓ | Alias ↓ | DISTS ↓ | MS-SSIM ↑ | PSNR ↑ dB | Composite ↓ |
|---|---|---|---|---|---|---|---|---|---|
| Input | 0.0000 | 0.1587 | 0.1400 | 0.1831 | 0.2200 | 0.1323 | 0.9718 | 28.13 | 0.8029 |
| Acuity HQ 0.8/0.73/0.0/0.0 | 0.0220 | 0.1071 | 0.0843 | 0.1402 | 0.1856 | 0.1191 | 0.9727 | 28.74 | 0.7116 |
| Acuity Fast 0.8/0.73/0.0/0.0 | 0.0216 | 0.1090 | 0.0865 | 0.1447 | 0.1798 | 0.1208 | 0.9726 | 28.70 | 0.7170 |
| Original Acuity 0.5 | 0.0212 | 0.1125 | 0.0901 | 0.1474 | 0.1748 | 0.1211 | 0.9723 | 28.58 | 0.7274 |
| AMD CAS 0.0 | 0.0339 | 0.1181 | 0.1011 | 0.1736 | 0.2067 | 0.1259 | 0.9717 | 28.46 | 0.8052 |
| ReShade CAS 0.0/0.5 | 0.0076 | 0.1369 | 0.1193 | 0.1761 | 0.2124 | 0.1277 | 0.9723 | 28.41 | 0.7795 |
| RCAS 1.0/True | 0.0087 | 0.1340 | 0.1166 | 0.1733 | 0.2112 | 0.1267 | 0.9724 | 28.42 | 0.7719 |
| NIS 0.125 | 0.0182 | 0.1315 | 0.1106 | 0.1602 | 0.1962 | 0.1256 | 0.9722 | 28.56 | 0.7714 |
| LumaSharpen 0.65/0.035/3/1.0 | 0.0249 | 0.1203 | 0.1013 | 0.1631 | 0.2030 | 0.1227 | 0.9724 | 28.84 | 0.7599 |
| AdaptiveSharpen 0.25 | 0.0181 | 0.1266 | 0.1127 | 0.1611 | 0.2088 | 0.1237 | 0.9726 | 28.73 | 0.7642 |

### Benchmarked defaults

| Setting | Sharp LPIPS ↓ | Blur ↓ | Upscale ↓ | Noise ↓ | Alias ↓ | Composite ↓ |
|---|---|---|---|---|---|---|
| Acuity HQ 0.8/0.73/0.0/0.0 | 0.0220 | 0.1071 | 0.0843 | 0.1402 | 0.1856 | 0.7116 |
| Acuity Fast 0.8/0.73/0.0/0.0 | 0.0216 | 0.1090 | 0.0865 | 0.1447 | 0.1798 | 0.7170 |
| Original Acuity 1.0 | 0.0541 | 0.0934 | 0.0738 | 0.1388 | 0.1569 | 0.7777 |
| AMD CAS 0.0 | 0.0339 | 0.1181 | 0.1011 | 0.1736 | 0.2067 | 0.8052 |
| ReShade CAS 0.0/1.0 | 0.0270 | 0.1211 | 0.1042 | 0.1747 | 0.2081 | 0.7975 |
| RCAS 0.2/False | 0.0919 | 0.1096 | 0.0965 | 0.2025 | 0.2118 | 0.9589 |
| NIS 0.5 | 0.1278 | 0.1022 | 0.0830 | 0.1540 | 0.1725 | 0.9887 |
| LumaSharpen 0.65/0.035/1/1.0 | 0.0256 | 0.1195 | 0.1006 | 0.1632 | 0.2027 | 0.7615 |
| AdaptiveSharpen 1.0 | 0.0887 | 0.1090 | 0.1040 | 0.1639 | 0.2130 | 0.9254 |

### Texture-gain-matched operating points

Each native setting was picked on training images by proximity to Acuity HQ's band-pass texture gain. The gains reported below are measured on the held-out images. This is an objective acutance proxy.

| Setting | Texture gain dB | LPIPS ↓ | Gradient error ↓ | Chroma error ↓ |
|---|---|---|---|---|
| Acuity HQ 0.8/0.73/0.0/0.0 | +2.49 | 0.1293 | 51.76 | 8.54 |
| Acuity Fast 0.8/0.73/0.0/0.0 | +2.37 | 0.1300 | 51.78 | 8.12 |
| Original Acuity 0.5 | +2.21 | 0.1312 | 52.41 | 7.15 |
| AMD CAS 0.25 | +2.38 | 0.1482 | 54.05 | 9.48 |
| ReShade CAS 1.0/0.5 | +2.24 | 0.1531 | 54.58 | 9.87 |
| RCAS 0.2/True | +2.32 | 0.1476 | 53.89 | 9.05 |
| NIS 0.25 | +2.64 | 0.1343 | 53.79 | 7.22 |
| LumaSharpen 2.0/0.02/2/1.0 | +2.18 | 0.1547 | 53.14 | 7.29 |
| AdaptiveSharpen 0.45 | +2.86 | 0.1461 | 52.07 | 8.90 |

### Training-selected specialists

Each column uses that method's training-selected setting for the indicated family. The Acuity HQ row gives the single frozen default for comparison.

| Method | Blur LPIPS ↓ | Upscale ↓ | Noise ↓ | Alias ↓ |
|---|---|---|---|---|
| Acuity HQ | 0.1071 | 0.0843 | 0.1402 | 0.1856 |
| Original Acuity | 0.1002 (0.75) | 0.0738 (1.0) | 0.1407 (0.75) | 0.1625 (0.75) |
| AMD CAS | 0.1098 (0.5) | 0.0937 (0.5) | 0.1736 (0.0) | 0.2067 (0.0) |
| ReShade CAS | 0.1128 (0.5/1.0) | 0.0969 (0.5/1.0) | 0.1790 (0.0/0.25) | 0.2098 (0.0/0.75) |
| RCAS | 0.1101 (0.1/True) | 0.0979 (0.4/False) | 0.1758 (1.5/True) | 0.2094 (0.7/True) |
| NIS | 0.1145 (0.25) | 0.0839 (0.375) | 0.1494 (0.25) | 0.1809 (0.25) |
| LumaSharpen | 0.1030 (1.25/0.07/1/1.0) | 0.0847 (1.25/0.07/1/1.0) | 0.1584 (1.25/0.07/2/1.0) | 0.2044 (0.65/0.02/0/1.0) |
| AdaptiveSharpen | 0.1161 (0.45) | 0.1051 (0.45) | 0.1565 (0.45) | 0.2088 (0.25) |

### Paired uncertainty

The entries are Acuity HQ minus the training-selected challenger. The 95% percentile intervals resample source images with all variants from each source kept together. Negative LPIPS differences favor Acuity.

| Challenger | Sharp | Blur | Upscale | Noise | Alias |
|---|---|---|---|---|---|
| Original Acuity | +0.0009 [-0.0006, +0.0024] | -0.0054 [-0.0060, -0.0047] | -0.0058 [-0.0064, -0.0050] | -0.0072 [-0.0078, -0.0066] | +0.0108 [+0.0094, +0.0123] |
| AMD CAS | -0.0119 [-0.0163, -0.0076] | -0.0110 [-0.0128, -0.0092] | -0.0168 [-0.0189, -0.0147] | -0.0334 [-0.0392, -0.0276] | -0.0211 [-0.0233, -0.0190] |
| ReShade CAS | +0.0145 [+0.0119, +0.0171] | -0.0298 [-0.0319, -0.0278] | -0.0349 [-0.0379, -0.0320] | -0.0359 [-0.0386, -0.0331] | -0.0268 [-0.0295, -0.0242] |
| RCAS | +0.0133 [+0.0107, +0.0160] | -0.0269 [-0.0289, -0.0249] | -0.0323 [-0.0352, -0.0295] | -0.0331 [-0.0357, -0.0303] | -0.0256 [-0.0284, -0.0230] |
| NIS | +0.0039 [+0.0005, +0.0072] | -0.0244 [-0.0261, -0.0226] | -0.0262 [-0.0286, -0.0238] | -0.0200 [-0.0219, -0.0181] | -0.0106 [-0.0128, -0.0085] |
| LumaSharpen | -0.0029 [-0.0061, +0.0003] | -0.0132 [-0.0145, -0.0120] | -0.0170 [-0.0188, -0.0152] | -0.0229 [-0.0259, -0.0198] | -0.0174 [-0.0191, -0.0158] |
| AdaptiveSharpen | +0.0040 [+0.0013, +0.0067] | -0.0195 [-0.0213, -0.0177] | -0.0283 [-0.0312, -0.0256] | -0.0209 [-0.0230, -0.0189] | -0.0232 [-0.0255, -0.0211] |

### Preset checks

These variants are the prespecified development targets for each preset.

| Preset | Setting | Default LPIPS ↓ | Preset LPIPS ↓ | Default loss ↓ | Preset loss ↓ |
|---|---|---|---|---|---|
| mild | Acuity HQ 0.55/0.62/0.0/0.0 | 0.0213 | 0.0217 | 0.3942 | 0.3883 |
| heavy | Acuity HQ 1.85/0.82/0.0/0.0 | 0.2073 | 0.1655 | 0.7320 | 0.6632 |
| up67 | Acuity HQ 0.9/0.73/0.0/0.025 | 0.0558 | 0.0529 | 0.5485 | 0.5413 |
| up50 | Acuity HQ 1.45/0.73/0.0/0.012 | 0.1529 | 0.1232 | 0.6681 | 0.6155 |
| noise | Acuity HQ 0.8/0.62/0.0/0.0 | 0.1466 | 0.1400 | 0.7082 | 0.6911 |

### Reference-guided oracle

The oracle chooses among the frozen settings of a method separately for each source and input variant, using reference LPIPS. These values bound the selection gain available within this shortlist.

| Method | Settings | Blur ↓ | Upscale ↓ | Noise ↓ | Alias ↓ |
|---|---|---|---|---|---|
| Acuity HQ | 6 | 0.0829 | 0.0674 | 0.1239 | 0.1694 |
| Acuity Fast | 1 | 0.1090 | 0.0865 | 0.1447 | 0.1798 |
| Original Acuity | 3 | 0.0905 | 0.0719 | 0.1336 | 0.1560 |
| AMD CAS | 3 | 0.1081 | 0.0925 | 0.1668 | 0.2053 |
| ReShade CAS | 6 | 0.1117 | 0.0961 | 0.1536 | 0.2069 |
| RCAS | 7 | 0.1021 | 0.0899 | 0.1488 | 0.2057 |
| NIS | 4 | 0.0922 | 0.0753 | 0.1268 | 0.1702 |
| LumaSharpen | 6 | 0.1006 | 0.0837 | 0.1442 | 0.1986 |
| AdaptiveSharpen | 3 | 0.1024 | 0.0947 | 0.1433 | 0.2053 |

[Per-variant metric distributions](test_statistics.csv) · [Per-image data](test_spatial.json) · [Family distributions](test_spatial_summary.json) · [Full images, crops and worst cases](figures)

## Controlled edge, texture and noise probes

| Setting | Mean width px | Max overshoot % | Max undershoot % | Ringing RMS % | Halo width px | Luma noise peak | Chroma noise peak | Ramp changed |
|---|---|---|---|---|---|---|---|---|
| Input | 2.27 | 0.00 | 0.00 | 0.00 | 0.00 | 1.000× | 1.000× | 0.0% |
| Acuity HQ 0.8/0.73/0.0/0.0 | 1.72 | 4.64 | 7.19 | 0.51 | 0.35 | 1.086× | 1.000× | 0.0% |
| Acuity Fast 0.8/0.73/0.0/0.0 | 1.66 | 5.33 | 7.15 | 0.33 | 0.19 | 1.102× | 1.000× | 0.0% |
| Original Acuity 0.5 | 1.65 | 1.31 | 1.31 | 0.06 | 0.03 | 1.126× | 1.000× | 0.0% |
| AMD CAS 0.0 | 1.88 | 4.36 | 10.02 | 0.69 | 0.53 | 1.940× | 2.011× | 1.9% |
| ReShade CAS 0.0/0.5 | 2.04 | 2.31 | 4.36 | 0.20 | 0.08 | 1.469× | 1.461× | 0.0% |
| RCAS 1.0/True | 2.04 | 1.31 | 4.36 | 0.45 | 0.33 | 1.377× | 1.425× | 0.0% |
| NIS 0.125 | 2.05 | 0.00 | 0.00 | 0.00 | 0.00 | 1.294× | 1.000× | 0.0% |
| LumaSharpen 0.65/0.035/3/1.0 | 1.91 | 4.36 | 6.78 | 0.54 | 0.46 | 1.448× | 1.000× | 0.0% |
| AdaptiveSharpen 0.25 | 1.75 | 4.36 | 8.71 | 0.75 | 0.65 | 1.337× | 1.006× | 0.0% |

[Probe data](test_probes.json) · [Edge profile](figures/edge_profile.png) · [Low-contrast texture response](figures/texture_response.png)

## Measured quality and GPU cost

NVIDIA GeForce RTX 5070, 621.01 ran the complete techniques through D3D11 at RGBA8 SDR precision. Each timing uses 3 interleaved repeats of 120 draws per query on the same native-scale tile. Times are GPU timestamps. Host game integration costs are outside this measurement.

| Setting | 1920x1080 ms | 2560x1440 ms | 3840x2160 ms | Composite ↓ | 4K spatial frontier |
|---|---|---|---|---|---|
| RCAS 0.2/False | 0.015 | 0.027 | 0.062 | 0.9589 | Yes |
| RCAS 1.0/True | 0.018 | 0.033 | 0.075 | 0.7719 | Yes |
| LumaSharpen 0.65/0.035/1/1.0 | 0.019 | 0.034 | 0.077 | 0.7615 | Yes |
| LumaSharpen 0.65/0.035/3/1.0 | 0.019 | 0.034 | 0.078 | 0.7599 | Yes |
| AMD CAS 0.0 | 0.020 | 0.036 | 0.081 | 0.8052 | — |
| Original Acuity 0.5 | 0.025 | 0.045 | 0.101 | 0.7274 | Yes |
| Original Acuity 1.0 | 0.025 | 0.045 | 0.102 | 0.7777 | — |
| ReShade CAS 0.0/0.5 | 0.027 | 0.049 | 0.112 | 0.7795 | — |
| ReShade CAS 0.0/1.0 | 0.027 | 0.049 | 0.112 | 0.7975 | — |
| NIS 0.125 | 0.029 | 0.050 | 0.119 | 0.7714 | — |
| NIS 0.5 | 0.029 | 0.050 | 0.119 | 0.9887 | — |
| Acuity Fast 0.8/0.73/0.0/0.0 | 0.042 | 0.076 | 0.174 | 0.7170 | Yes |
| Acuity HQ 0.8/0.73/0.0/0.0 | 0.056 | 0.100 | 0.230 | 0.7116 | Yes |
| Original Acuity temporal 1.0 | 0.050 | 0.091 | 0.346 | — | — |
| Acuity Fast 0.8/0.73/0.0/0.0 temporal | 0.072 | 0.131 | 0.392 | — | — |
| Acuity HQ 0.8/0.73/0.0/0.0 temporal | 0.091 | 0.165 | 0.486 | — | — |
| AdaptiveSharpen 0.25 | 0.134 | 0.242 | 0.572 | 0.7642 | — |
| AdaptiveSharpen 1.0 | 0.135 | 0.243 | 0.575 | 0.9254 | — |

A spatial operating point is on the measured frontier if none of the timed operating points gives both lower cost and lower error. The temporal techniques have a separate motion objective below.

[Timestamp samples](gpu_timing.json) · [4K spatial Pareto plot](figures/pareto_4k.png)

## Native temporal results

Motion-compensated flicker measures the change in reconstruction error after warping by the known synthetic motion. Flicker, gradient error and event residuals use units of 1/1000 normalized luma. Trails measure the difference from the corresponding spatial technique in event regions.

| Mode | FPS | Motion-comp. flicker ↓ | Flicker ↓ | Correction change RMS | Gradient error ↓ | LPIPS ↓ |
|---|---|---|---|---|---|---|
| Input | 30 | 15.386 | 20.822 | 0.000 | 45.665 | 0.0887 |
| Input | 60 | 15.034 | 18.179 | 0.000 | 45.528 | 0.0870 |
| Input | 120 | 14.705 | 16.342 | 0.000 | 45.662 | 0.0866 |
| Acuity spatial | 30 | 17.609 | 20.838 | 9.516 | 37.267 | 0.0433 |
| Acuity spatial | 60 | 17.488 | 19.677 | 9.393 | 37.064 | 0.0421 |
| Acuity spatial | 120 | 17.477 | 18.909 | 9.380 | 37.254 | 0.0416 |
| Acuity temporal | 30 | 17.322 | 20.553 | 9.026 | 37.185 | 0.0436 |
| Acuity temporal | 60 | 16.830 | 18.984 | 8.302 | 36.843 | 0.0429 |
| Acuity temporal | 120 | 16.402 | 17.764 | 7.678 | 36.985 | 0.0431 |
| Acuity fast | 30 | 17.133 | 20.757 | 10.006 | 38.774 | 0.0466 |
| Acuity fast | 60 | 16.917 | 19.277 | 9.856 | 38.580 | 0.0454 |
| Acuity fast | 120 | 16.802 | 18.277 | 9.866 | 38.761 | 0.0449 |
| Original spatial | 30 | 19.669 | 23.648 | 22.210 | 43.957 | 0.0420 |
| Original spatial | 60 | 19.127 | 21.935 | 21.713 | 43.788 | 0.0412 |
| Original spatial | 120 | 18.765 | 20.599 | 21.716 | 43.966 | 0.0407 |
| Original temporal | 30 | 18.599 | 22.465 | 18.210 | 42.783 | 0.0415 |
| Original temporal | 60 | 17.693 | 20.358 | 16.708 | 42.196 | 0.0406 |
| Original temporal | 120 | 17.102 | 18.772 | 15.886 | 42.170 | 0.0401 |
| RCAS | 30 | 18.603 | 21.694 | 8.403 | 38.455 | 0.0476 |
| RCAS | 60 | 18.552 | 20.799 | 8.242 | 38.283 | 0.0462 |
| RCAS | 120 | 18.615 | 20.164 | 8.149 | 38.480 | 0.0457 |
| AMD CAS | 30 | 18.987 | 22.041 | 8.356 | 38.482 | 0.0484 |
| AMD CAS | 60 | 18.970 | 21.213 | 8.166 | 38.308 | 0.0469 |
| AMD CAS | 120 | 19.060 | 20.621 | 8.085 | 38.509 | 0.0464 |
| ReShade CAS | 30 | 19.051 | 22.256 | 8.133 | 39.528 | 0.0525 |
| ReShade CAS | 60 | 19.034 | 21.352 | 7.951 | 39.364 | 0.0511 |
| ReShade CAS | 120 | 19.121 | 20.716 | 7.867 | 39.557 | 0.0507 |
| NIS | 30 | 19.646 | 22.860 | 15.723 | 37.987 | 0.0460 |
| NIS | 60 | 19.499 | 21.831 | 15.550 | 37.765 | 0.0446 |
| NIS | 120 | 19.473 | 21.076 | 15.599 | 37.976 | 0.0441 |
| LumaSharpen | 30 | 18.347 | 21.886 | 7.589 | 40.753 | 0.0595 |
| LumaSharpen | 60 | 18.214 | 20.626 | 7.456 | 40.586 | 0.0581 |
| LumaSharpen | 120 | 18.143 | 19.711 | 7.414 | 40.760 | 0.0577 |
| AdaptiveSharpen | 30 | 18.805 | 21.789 | 10.254 | 36.589 | 0.0481 |
| AdaptiveSharpen | 60 | 18.659 | 20.839 | 10.089 | 36.385 | 0.0466 |
| AdaptiveSharpen | 120 | 18.601 | 20.115 | 10.048 | 36.597 | 0.0461 |

| 60 FPS sequence | Input | Acuity spatial | Acuity temporal | Original temporal | Acuity trail | Original trail | Acuity carryover at frames 0/1/2/4 |
|---|---|---|---|---|---|---|---|
| jitter | 13.125 | 15.659 | 14.562 | 13.808 | — | — | — |
| render_noise | 28.736 | 36.670 | 35.634 | 38.073 | — | — | — |
| pan_slow | 14.525 | 16.441 | 15.969 | 17.191 | — | — | — |
| pan_fast | 16.988 | 18.270 | 18.286 | 21.046 | — | — | — |
| foliage | 13.306 | 14.830 | 14.147 | 15.363 | — | — | — |
| thin_geometry | 12.975 | 14.884 | 14.388 | 15.386 | — | — | — |
| specular_shadow | 11.724 | 13.235 | 12.909 | 14.928 | — | — | — |
| disocclusion | 13.628 | 15.157 | 14.878 | 16.550 | 1.042 | 3.031 | — |
| cut | 13.197 | 15.748 | 14.648 | 13.881 | 0.013 | 0.029 | 0.008 / 0.006 / 0.003 / 0.001 |
| exposure | 14.044 | 16.667 | 15.602 | 14.795 | 0.014 | 0.260 | 0.010 / 0.006 / 0.002 / 0.000 |
| settings | 13.125 | 14.808 | 14.112 | 13.602 | 0.003 | 4.037 | 0.000 / 0.000 / 0.000 / 0.000 |

[Per-sequence metrics](test_motion.json) · [Side-by-side motion and difference videos](motion)

## External rendered video pairs

The scored frames come from pinned Intel CGVQD pairs with a clean aligned reference. Four positions in each sequence were selected by fixed fractions of its duration. The test uses native 384-pixel crops.

| CGVQD category | Pairs | Method | LPIPS ↓ | DISTS ↓ | MS-SSIM ↑ | PSNR ↑ dB |
|---|---|---|---|---|---|---|
| alsarr_shading_budget | 4 | Input | 0.1300 | 0.1487 | 0.9615 | 27.18 |
| alsarr_shading_budget | 4 | Acuity HQ | 0.1337 | 0.1596 | 0.9612 | 26.93 |
| alsarr_shading_budget | 4 | Acuity Fast | 0.1330 | 0.1583 | 0.9612 | 26.94 |
| alsarr_shading_budget | 4 | Original Acuity | 0.1354 | 0.1629 | 0.9607 | 26.76 |
| alsarr_shading_budget | 4 | AMD CAS | 0.1454 | 0.1769 | 0.9578 | 26.37 |
| alsarr_shading_budget | 4 | ReShade CAS | 0.1349 | 0.1620 | 0.9601 | 26.88 |
| alsarr_shading_budget | 4 | RCAS | 0.1354 | 0.1639 | 0.9599 | 26.90 |
| alsarr_shading_budget | 4 | NIS | 0.1382 | 0.1583 | 0.9593 | 26.51 |
| alsarr_shading_budget | 4 | LumaSharpen | 0.1491 | 0.1755 | 0.9577 | 26.32 |
| alsarr_shading_budget | 4 | AdaptiveSharpen | 0.1380 | 0.1599 | 0.9597 | 26.66 |
| nppd_spp | 4 | Input | 0.1297 | 0.1062 | 0.9413 | 25.66 |
| nppd_spp | 4 | Acuity HQ | 0.1223 | 0.1023 | 0.9401 | 25.30 |
| nppd_spp | 4 | Acuity Fast | 0.1222 | 0.1032 | 0.9401 | 25.32 |
| nppd_spp | 4 | Original Acuity | 0.1216 | 0.1017 | 0.9399 | 25.33 |
| nppd_spp | 4 | AMD CAS | 0.1240 | 0.0944 | 0.9383 | 25.14 |
| nppd_spp | 4 | ReShade CAS | 0.1234 | 0.0982 | 0.9404 | 25.50 |
| nppd_spp | 4 | RCAS | 0.1231 | 0.0979 | 0.9404 | 25.52 |
| nppd_spp | 4 | NIS | 0.1269 | 0.1011 | 0.9395 | 25.34 |
| nppd_spp | 4 | LumaSharpen | 0.1242 | 0.0976 | 0.9392 | 25.31 |
| nppd_spp | 4 | AdaptiveSharpen | 0.1251 | 0.1020 | 0.9399 | 25.28 |
| xess_input_scale | 12 | Input | 0.0678 | 0.0725 | 0.9676 | 33.73 |
| xess_input_scale | 12 | Acuity HQ | 0.0661 | 0.0847 | 0.9664 | 32.26 |
| xess_input_scale | 12 | Acuity Fast | 0.0653 | 0.0858 | 0.9665 | 32.38 |
| xess_input_scale | 12 | Original Acuity | 0.0647 | 0.0824 | 0.9664 | 32.55 |
| xess_input_scale | 12 | AMD CAS | 0.0708 | 0.0885 | 0.9653 | 31.92 |
| xess_input_scale | 12 | ReShade CAS | 0.0639 | 0.0761 | 0.9670 | 33.04 |
| xess_input_scale | 12 | RCAS | 0.0639 | 0.0761 | 0.9669 | 32.95 |
| xess_input_scale | 12 | NIS | 0.0675 | 0.0734 | 0.9667 | 32.96 |
| xess_input_scale | 12 | LumaSharpen | 0.0655 | 0.0776 | 0.9661 | 32.55 |
| xess_input_scale | 12 | AdaptiveSharpen | 0.0666 | 0.0764 | 0.9663 | 32.58 |

[Frame-level metrics and pairing metadata](test_rendered.json)
