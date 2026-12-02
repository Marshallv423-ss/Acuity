# Third-party notices

Acuity itself (`Acuity.fx` and the project's own scripts) is MIT-licensed; see [LICENSE](LICENSE).

## Code included in this repository

`bench/gpu/cas.hlsl` and `bench/gpu/rcas.hlsl` are compact benchmark ports of AMD FidelityFX Contrast Adaptive Sharpening and of FSR 1 Robust Contrast Adaptive Sharpening. They are derived from the following MIT-licensed sources:

- AMD FidelityFX CAS: Copyright (c) 2020 Advanced Micro Devices, Inc. All rights reserved.
- AMD FidelityFX Super Resolution 1 (RCAS): Copyright (c) 2021 Advanced Micro Devices, Inc. All rights reserved.

> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

`.claude/skills/reshadefx-optimization/` is a copy of the reshadefx-optimization agent skill (MIT, Copyright (c) 2026 Christian Cann Schuldt Jensen; licence in that folder), with an Acuity overrides section added.

The `bench/reference/amd_*.hlsl` wrappers contain no AMD code. They `#include` the SDK headers from `bench/ext` at build time.

## Fetched at setup, not redistributed

These are pinned under `bench/ext/`, which is not tracked (see [REPRODUCE.md](bench/research/REPRODUCE.md)). Each is used under its own licence:

| Component | Use | Licence |
|---|---|---|
| AMD FidelityFX CAS, FSR 1 | competitor baselines | MIT (AMD) |
| NVIDIA Image Scaling (NIS) | competitor baseline | MIT (NVIDIA) |
| ReShade (`reshadefxc` build) | FX compiler | BSD 3-Clause (Patrick Mours) |
| reshade-shaders, SweetFX | competitor shaders (LumaSharpen, AdaptiveSharpen, CAS ports) | per-shader licences; SweetFX MIT (CeeJayDK) |
| SPIRV-Headers | ReShade build dependency | MIT-style (Khronos) |
| LPIPS, DISTS, pytorch_msssim, CGVQM | metrics | their respective upstream licences |
| ReShade Testing Initiative (fxstat, reshadefx_cli_fixed, reshadefx_rga, reshadefx_coverage) | static cost and compile checks (`bench/build_rti.bat`) | BSD 3-Clause (CeeJayDK) |
| SPIRV-Tools | RTI build dependency (SPIR-V optimiser) | Apache 2.0 (Khronos) |
| AMD Radeon GPU Analyzer 2.15 | RDNA ISA statistics | AMD EULA (binary download, not redistributed) |
| SweetOpt (`sopt-fx`) | optimisation suggestions, run as a tool only; none of its code is in Acuity.fx | GPL (see upstream) |

Datasets (BSDS500, Kodak, Urban100, CGVQD) are read locally and are not included in this repository; each remains under its owner's terms. Committed figures under `bench/research/figures*` and `bench/research/motion` contain images and crops derived from these datasets, used for research comparison. `bench/research/ingame/` holds one game capture taken by the user.
