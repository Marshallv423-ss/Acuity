# Reproduce the Acuity evaluation

Use the `bench` directory as the working directory. The native harness uses Windows, an x64 MSVC C++ toolchain and a D3D11 GPU. The published runs used NVIDIA RTX 5070 and CUDA-enabled PyTorch. ReShade FX compiles the shipping effect and the ReShade competitors. FFmpeg on `PATH` writes the motion comparison videos.

## Inputs and tools

The motion and image scripts use Python 3.12, PyTorch, torchvision, NumPy, Pillow, OpenCV and Matplotlib. The measured environment used PyTorch 2.11.0+cu128 and torchvision 0.26.0+cu128. Use the CUDA versions appropriate for the machine. LPIPS AlexNet and DISTS VGG16 use their published weights. BSDS500 downloads are checked against a SHA-256 in the preparation script. CGVQD is read locally under its dataset license.

```powershell
python -m pip install numpy pillow opencv-python-headless matplotlib lpips==0.1.4
python -m pip install --target ext/metrics --no-deps dists-pytorch==0.1 pytorch-msssim==1.0.0
python prepare_restoration_data.py --split train val
cmd /d /c build\build_fxc.bat
cmd /d /c gpu\build.bat
```

The source checkouts below go under `bench/ext`. The workspace already contains these pinned sources. A fresh checkout can be made from the linked repository and the specified revision.

| Directory | Revision | Vendor source |
|---|---|---|
| `cas` | `9fabcc9a2c45f958aff55ddfda337e74ef894b7f` | [AMD FidelityFX CAS](https://github.com/GPUOpen-Effects/FidelityFX-CAS) |
| `fsr1` | `a21ffb8f6c13233ba336352bdff293894c706575` | [AMD FidelityFX FSR](https://github.com/GPUOpen-Effects/FidelityFX-FSR) |
| `nis` | `35e13ba316c98eeecf16f37eae70ce88019911f6` | [NVIDIA Image Scaling](https://github.com/NVIDIAGameWorks/NVIDIAImageScaling) |
| `reshade` | `ebc5773aa55f01b7d483a3b3d36f21913a28511b` | [ReShade](https://github.com/crosire/reshade) |
| `reshade-shaders` | `fd0022170615ce0d8162d219bff07232fa6dd84f` | [ReShade shader collection](https://github.com/crosire/reshade-shaders) |
| `rs-legacy` | `bcb5ba54199f4455026dd8ba66dc1b74461d3152` | [ReShade shader collection](https://github.com/crosire/reshade-shaders) |
| `spirv-headers` | `f6f78c717057ac7f5f3ea021f3f962aaf9d4da7e` | [Khronos SPIR-V Headers](https://github.com/KhronosGroup/SPIRV-Headers) |
| `sweetfx` | `93ddf39b357f5da534ed6d34ba4ec8cc7dcfa361` | [SweetFX](https://github.com/CeeJayDK/SweetFX) |

## Tuning and ablations

The development studies use the official training and validation partitions. The optimizer uses seed 64031 and batches of eight images by default. Separate result paths let you reproduce the runs without overwriting the recorded evidence.

```powershell
$acuityRun = 'research/reproduced'
New-Item -ItemType Directory -Force -Path $acuityRun | Out-Null
python fit_spatial.py --steps 260 --train-count 40 --val-count 16 --models fixed13 scale13 peaks13 shrink13 direction13 gamut13 scale9 --output "$acuityRun/spatial_cycle1.json"
python fit_spatial.py --steps 480 --train-count 64 --val-count 20 --sharp-weight 0.18 --perceptual-weight 0.64 --models fixed13 scale13 peaks13 shrink13 overlap13 overlap9 overlap25 --output "$acuityRun/spatial_cycle2.json"
python fit_spatial.py --steps 510 --train-count 80 --val-count 20 --sharp-weight 0.20 --perceptual-weight 0.68 --models overlap13 overlap25 bands13 bands25 agree25 lean25 --output "$acuityRun/spatial_cycle3.json"
python benchmark_spatial.py --split train --count 12 --core --no-dists --sweep --output "$acuityRun/training_native_sweep.json"
python select_settings.py --split train --count 12 --tuning "$acuityRun/training_candidate_sweep.json" --native "$acuityRun/training_native_sweep.json" --shortlist "$acuityRun/validation_shortlist.json"
python benchmark_spatial.py --split val --count 20 --selected "$acuityRun/validation_shortlist.json" --no-dists --output "$acuityRun/validation_selected.json"
```

The GLSL and SPIR-V checks are compiler checks. D3D11 checks also execute the effect and compare it with the numerical reference. Run timings with unrelated GPU workloads idle.

```powershell
python validate_compile.py --output "$acuityRun/candidate_compile.json"
python candidate_gpu.py --output "$acuityRun/candidate_gpu_validation.json"
python time_restoration.py --roles research/validation_shortlist_roles.json --output "$acuityRun/gpu_timing.json"
```

## Frozen evaluation

The commands below replay the published configuration. For an independent experiment, choose settings on training and validation images and commit them before viewing your new holdout.

```powershell
Copy-Item -LiteralPath research/validation_shortlist_roles.json -Destination $acuityRun
python prepare_restoration_data.py --split test
python benchmark_spatial.py --split test --count 48 --selected research/validation_shortlist.json --output "$acuityRun/test_spatial.json"
python restoration_probes.py --selected research/validation_shortlist.json --output "$acuityRun/test_probes.json"
python benchmark_motion.py --roles research/validation_shortlist_roles.json --output "$acuityRun/test_motion.json" --visuals "$acuityRun/motion"
python benchmark_rendered.py --roles research/validation_shortlist_roles.json --output "$acuityRun/test_rendered.json"
python make_comparison_figures.py --results "$acuityRun/test_spatial.json" --roles research/validation_shortlist_roles.json --probes "$acuityRun/test_probes.json" --output "$acuityRun/figures"
python report_restoration.py --directory $acuityRun
```

The original Acuity is archived byte-for-byte. The older code and datasets in the workspace reproduce the historic results for comparison. [Original shader](../reference/AcuityOriginal.fx) · [Historical regeneration](historical_reproduction.json) · [Freeze manifest](evaluation_lock.json) · [Research log](README.md)

## Claude revision (after the Codex freeze)

Run from `bench`. The GPU runner gained `GPURUN_CS_GROUP` (compute workgroup edge, default 8) and `GPURUN_EFFECT_VS` (use the effect's own vertex shader, with the constant buffer also bound to the vertex stage). Acuity's pixel shaders read their settings from `AcuityVS`, so the Acuity harnesses set `GPURUN_EFFECT_VS=F__AcuityVS`. Rebuild it with `cmd /d /c gpu\build.bat`.

```powershell
python candidate_gpu.py --output research/claude_gpu_validation.json        # parity: HQ, Fast, Lite x 4 colour spaces, temporal sequences
python compile_matrix.py                                                     # 720 ReShade compiles -> research/claude_compile.json
python -u benchmark_spatial.py --split test --count 48 --selected research/claude_selected.json --no-dists --output research/claude_test_spatial.json
python -u benchmark_motion.py --roles research/validation_shortlist_roles.json --output research/claude_test_motion.json --fps 60
python time_claude.py                                                        # interleaved timing -> research/claude_timing.json
```

`exp_spatial.py` is the validation harness used for the design choices (torch variants scored with Codex's composite and edge probes). `perf_probe.py` and `acuity_gpu.py` time shader variants. In `candidate_ref.py`, `USE_PEAK_GATE = False` and `HQ_GREEN_CUE = False` reproduce the frozen candidate; `spatial(..., fast=2)` is the Lite mirror.

### Phase 4 (P5, now `ACUITY_ADAPTIVE=2`)

The phase 4 commands ran when P5 was mode 1. To reproduce them with the current mirror, set `$env:ACUITY_ADAPTIVE=2`.

Regional modes are drawn image by image (`native_baselines.stack`, `GPURUN_FRAMES` + `GPURUN_CB_UPDATES`). Set `ACUITY_ADAPTIVE=0` for the fixed mirror; the `Acuity * fixed` names select the fixed native build.

```powershell
python eval_p4.py                       # val + indep, P5 vs fixed/c00150c5 -> research/claude_p5_{val,indep}.json
python -u benchmark_spatial.py --split test --count 48 --selected research/claude_p5_selected.json --no-dists --output research/claude_test_p5_spatial.json
python _testsum.py research/claude_test_p5_spatial.json research/claude_test_p5_summary.json; python _testci.py > research/claude_test_p5_ci.txt
python -u benchmark_motion.py --roles research/validation_shortlist_roles.json --output research/claude_test_motion_p5.json --fps 60
$env:ACUITY_ADAPTIVE=0; python -u benchmark_motion.py --roles research/validation_shortlist_roles.json --output research/claude_test_motion_fixed.json --fps 60
python -u eval_cgvqd_full.py 4          # full 1024² CGVQD frames -> research/claude_cgvqd_full.json
python make_visuals_p5.py               # research/figures_p5/*.png
python make_frontier.py                 # research/figures_p5/frontier.png
python sev_cues2.py train 48            # scale-relative cue AUCs (section 6g)
python fit_p6.py sweep train 32; python fit_p6.py sweep val 40; python _fit2.py train; python _fit2.py val
```

### Phase 5 (P6, `ACUITY_ADAPTIVE=1`)

```
python _p6eval2.py            # needs the P6-era mirror (RELATIVE was removed) -> research/claude_p6b_val.json
python _probes6.py            # probes for modes 0/1/2 -> research/claude_p6_probes.json
python _cgvqd_p6.py           # CGVQD full frames -> research/claude_cgvqd_full_p6.json
python _ingame.py off1        # in-game capture offline at the user's settings
python time_claude.py         # includes "regional" (mode 2) rows -> research/claude_timing.json (P5 copy: claude_timing_p5.json)
```

### Phase 6–7 (P7 colour fix and hypothesis round)

```
python _gamut.py val; python _gamut2.py val; python _gamut2.py indep   # SDR colour: compress vs clamp
python _h1.py train 0,0.5,1,2 HQ,Lite                                   # H1 grain support curvature
python _h2.py train "1:0.7;1:1;1:1.4;2:0.5;2:0.7;2:1;4:0.4;4:0.6"       # H2 noise-floor estimator x kappa
python _h3.py                                                           # H3 isotropy gratings vs RCAS/CAS
python _h4.py train                                                     # H4 fine-pattern protection sweep
python _h5.py train 0,0.3,0.6,1.0 HQ,Lite; python _h5.py val 0,0.3,0.6 HQ,Fast,Lite; python _h5.py indep 0,0.3,0.6 HQ,Lite
python _time_modes.py                                                   # -> research/claude_timing_p7_modes.json
python -u benchmark_motion.py --roles research/validation_shortlist_roles.json --split val --output research/claude_val_motion_p7.json --fps 60
```
(`ACUITY_ADAPTIVE=2` / `0` for the mode-2 / fixed motion runs.)

### Phase 9 (P9 band term; matched-intensity real-render evaluation)

Splits: `p9_data.py` (dev = CGVQD xess_input_scale + nppd_spp + alsarr; val = xess_synthetic Park/Street; test = xess_synthetic Bridge + spp Jungle1/2 + nvfruc, run once). Matched intensity uses g_mid, the 0.10–0.30 c/px luma gain.

```powershell
python _p9_spectral.py            # research/claude_p9_spectral.json (amplitude ratio, coherence, Wiener gain)
python _p9_align.py               # research/claude_p9_align.json
python _p9_budget.py              # research/claude_p9_budget.json (P8 gain budget)
python _p9_pareto.py dev research/claude_p9_pareto_dev_ship.json Input Ship "P8 HQ S" "P8 Fast S"
python _p9_pareto.py bsds_val research/claude_p9_pareto_bsds_ship.json Input Ship "P8 HQ S" "P8 Fast S"
python _p9_pareto.py val research/claude_p9_pareto_val_ship.json Input Ship "P8 HQ s" "P8 Fast S0.8" "P8 Lite s0.8" USM1.0 "AMD CAS" RCAS NIS LumaSharpen AdaptiveSharpen Original
python _p9_pareto.py test research/claude_p9_test.json Input Ship "P8 HQ s" "P8 Fast S0.8" "P8 Lite s0.8" USM1.0 "AMD CAS" RCAS NIS LumaSharpen AdaptiveSharpen Original
python _p9_probes.py              # research/claude_p9_probes.json
python _p9_motion.py              # research/claude_p9_motion_val.json
python _time_modes9.py            # research/claude_timing_p9_modes.json (game closed)
```

Candidate names are prefixes; `Ship …` rows run the mirror with `BAND` on, `P8 …` rows with `BAND = None`. Prototype families (`Band`, `B9`, `Hyb`, `Ad`, `P9`, `P9w`, `P9n`) are in `p9_proto.py`.

P10 (H19) and the rejected H16/H18 runs (`Ship …` rows now use the P10 mirror, `BAND = (4.0, 3.0, 0.2)`):

```powershell
python _p9_pareto.py dev research/claude_p9_h19b_dev.json Input "H19 r1.0 k3.5" "H19 r1.0 k4.0" "H19 r1.25" "Ship HQ"
python _p9_pareto.py val research/claude_p10_val.json Input Ship "P8 HQ s" USM1.0 "AMD CAS" RCAS NIS LumaSharpen AdaptiveSharpen Original
python _p9_pareto.py test research/claude_p10_test.json Input Ship USM1.0 "AMD CAS" RCAS NIS LumaSharpen AdaptiveSharpen Original
python _p9_pareto.py indep research/claude_p10_indep.json Input "Ship HQ"
python _p9_h19probe.py            # research/claude_p9_h19_probes.json
python _p9_w1.py                  # research/claude_p9_w1.json (Stability effect, P8 vs P9)
python _time_modes10.py           # research/claude_timing_p10_modes.json (game closed)
```

P11 (H17, band term in Lite). `Ship Lite …` rows run the mirror with `BAND`; `P8 Lite …` rows are P10 Lite (Lite was unchanged from P8 to P10):

```powershell
python _p9_pareto.py dev research/claude_p10_h17_dev.json Input H17 "P8 Lite" "Ship HQ S0.8"      # also val, bsds_val
python _p9_pareto.py dev research/claude_p11_h17c_dev.json Input "H17g K4" H17c "P8 Lite"       # also val, bsds_val
python _p11_mircheck.py           # mirror vs p9_proto.lite9 (max 6e-7)
python _p9_pareto.py test research/claude_p11_test.json Input "Ship Lite" "Ship HQ S0.8" "P8 Lite" USM1.0 "AMD CAS" RCAS LumaSharpen
python _p9_pareto.py indep research/claude_p11_indep.json Input "Ship Lite" "P8 Lite" "Ship HQ S0.8"
python _p11_probes.py             # research/claude_p11_probes.json
python _time_modes11.py           # research/claude_timing_p11_modes.json (game closed)
python _p11_ingame.py; python _p11_ingame_repro.py; python _p11_ingame_gate.py   # in-game pairs in research/ingame/p11 (local only)
python _p9_pareto.py dev research/claude_p11_h21_dev.json "Ship HQ s" H21 USM1.0 Input   # also val; summary: python _matched.py <json> 1.15,1.2,1.25 "Ship HQ" H21 USM1.0
python _p9_pareto.py dev research/claude_p11_h22_dev.json Input "Ship HQ s" H22 "P8 HQ s" USM1.0   # also val, bsds_val
# FH6: download data/train-0000{0,1}-of-00002.parquet from huggingface.co/datasets/Botya/FH6-Temporal-Upscaling-Benchmark into bench/ext/fh6
python _p9_pareto.py fh6_dev research/claude_p11_fh6_dev.json Input "Ship HQ s" "Ship Lite" "P8 HQ s" "P8 Lite s" USM1.0 "AMD CAS" RCAS NIS LumaSharpen AdaptiveSharpen   # also fh6_test (run once per frozen version)
python _p9_pareto.py dlss_test research/claude_p11_dlss_test.json Input "Ship HQ s" "Ship Lite" "P8 HQ s" "P8 Lite s" USM1.0 "AMD CAS" RCAS NIS LumaSharpen AdaptiveSharpen   # user captures in research/ingame/dlss (local)
python _p11_gameplay.py           # research/claude_p11_gameplay.json, ingame/p11/gameplay_crops.png (pairs 14-15, local)
python _p11_w2probes.py          # research/claude_p11_w2probes.json (HUD text, aliased vs AA gratings)
python _p9_pareto.py fresh research/claude_p11_fresh.json Input Ship "P8 HQ s" "P8 Lite s" USM1.0 "AMD CAS" RCAS NIS LumaSharpen AdaptiveSharpen Original   # fresh split, run once
python benchmark_motion.py --roles research/validation_shortlist_roles.json --split val --output research/claude_val_motion_p10.json --fps 60   # ACUITY_ADAPTIVE=2 for _mode2
```

## P12 (optimization; tools in TOOLS.md)

```powershell
build_rti.bat                     # RTI tools + SPIRV-Tools into bench/ext (MSVC); RGA 2.15 unpacked to bench/ext/rga
python _rti_baseline.py research/claude_rti_o1.json            # fxstat + RGA, all configs, perf and normal mode (P11: claude_rti_baseline_p11.json with baselines/AcuityP11.fx)
python _equiv_gpu.py ext/opt/Acuity_o1.fx research/claude_equiv_o1.json   # GPU bit-equivalence vs production on real frames
python _time_variants.py research/claude_timing_variants_o1.json P11=baselines/AcuityP11.fx nosat=ext/opt/Acuity_nosat.fx   # ACUITY_PERF_MODE=1 for _perf
python _time_breakdown.py research/claude_timing_breakdown_o1.json   # fixed / stats passes / regional+band per tier
python _time_variants.py research/claude_timing_variants_o3.json o1=ext/opt/Acuity_o1p.fx o3flat=ext/opt/Acuity_o3.fx   # O3 rejected
python candidate_gpu.py --output research/claude_gpu_validation_o1.json
python _time_modes12.py           # research/claude_timing_p12_modes.json (README table)
python _w1_hud.py                 # research/claude_w1_hud_dev.json (synthetic HUD over dev frames)
python _p9_pareto.py dev research/claude_p12_h24_dev.json Input "Ship HQ s" "Ship Lite" H24 USM1.0 LumaSharpen
```

## P14 and phase-10 studies

```powershell
python _time_variants.py research/claude_timing_variants_h25.json p12=../Acuity.fx h25=ext/opt/Acuity_h25.fx   # H25 timing (run on P12)
python _p9_pareto.py dev research/claude_p12_h25_dev.json "Ship Lite" "H25" USM1.0   # also val, fh6_dev, bsds_val with "Ship Lite" "H25 pin125"
python _p9_pareto.py splat_dev research/claude_p12_w15_splat_dev.json Input "Ship HQ s" "Ship Lite" "H22 99.0" "P8 HQ s" USM1.0 LumaSharpen "AMD CAS"
python _w15_cue.py                # input vs reference high/mid spectral ratio per family
python _w2_temporal.py fh6_dev research/claude_p12_w2_temporal_fh6_dev.json   # fh6_test once: claude_p13_w2_temporal_fh6_test.json
python candidate_gpu.py --output research/claude_gpu_validation_p14.json
python _equiv_gpu.py baselines/AcuityP12.fx research/claude_equiv_p14_vs_p12.json
python _time_variants.py research/claude_timing_variants_p14.json p12=baselines/AcuityP12.fx p14=../Acuity.fx
```

## P15 (opt-in ACUITY_LITE_FAST_BAND)

```powershell
# ext/opt/Acuity_p14_fastband.fx = Acuity.fx with the ACUITY_LITE_FAST_BAND default set to 1
python _fastband_parity.py ext/opt/Acuity_p14_fastband.fx research/claude_gpu_validation_fastband.json   # define on vs mirror LITE_KERNEL
python candidate_gpu.py --output research/claude_gpu_validation_p15.json
python _equiv_gpu.py baselines/AcuityP12.fx research/claude_equiv_p15_vs_p12.json   # default build: 0 codes
python _time_variants.py research/claude_timing_variants_p15.json p12=baselines/AcuityP12.fx p15=../Acuity.fx fastband=ext/opt/Acuity_p14_fastband.fx
```
