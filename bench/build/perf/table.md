| Setting | 1920×1080 | 3840×2160 | Composite |
|---|---:|---:|---:|
| **Acuity Lite** | **0.0155 ms** | **0.0621 ms** | **0.7321** |
| RCAS 0.2, no denoise | 0.0153 ms | 0.0620 ms | 0.9589 |
| RCAS 1.0 + denoise | 0.0184 ms | 0.0748 ms | 0.7719 |
| LumaSharpen | 0.0189 ms | 0.0767 ms | 0.7599 |
| AMD CAS | 0.0201 ms | 0.0810 ms | 0.8052 |
| Original Acuity | 0.0250 ms | 0.1014 ms | 0.7274 at 0.5 |
| ReShade CAS | 0.0274 ms | 0.1117 ms | 0.7795 |
| NIS | 0.0289 ms | 0.1186 ms | 0.7714 |
| **Acuity Fast** | 0.0429 ms | 0.1752 ms | 0.7161 |
| **Acuity HQ** | 0.0529 ms | 0.2162 ms | **0.7115** |
| **Acuity HQ temporal** | 0.0748 ms | 0.3728 ms | — |
| Codex Fast / HQ / HQ temporal (frozen) | 0.0421 / 0.0558 / 0.0919 ms | 0.1722 / 0.2289 / 0.4864 ms | 0.7170 / 0.7116 / — |
| AdaptiveSharpen | 0.1352 ms | 0.5738 ms | 0.7642 |

Lite ties the fastest competitor, RCAS without its denoiser, at both resolutions (within 1%), and is faster than all the others. Against each competitor's best-composite setting, Lite is better on:
- the held-out composite
- blur, upscale, noise and alias LPIPS
- motion stability

It also has lower overshoot than every competitor that sharpens edges noticeably. RCAS with denoise and the half-strength ReShade CAS change already-sharp images less (0.0087 and 0.0076 vs 0.0161 LPIPS), but they also restore much less. HQ remains the best-quality mode. It is 5.5% faster than the frozen HQ, and its temporal mode is 23% faster.

The settings are resolved once per draw in the vertex shader and passed to the pixel shader as constant `nointerpolation` inputs. That alone made Lite 12% faster, and it was the largest remaining overhead in the cheap tier. These refactors were made after the held-out quality runs; they match the same reference mirror within the parity tolerances, so the quality results above still apply.

