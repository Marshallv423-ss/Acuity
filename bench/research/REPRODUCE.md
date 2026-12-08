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

## NG research cycle (2026-12-02; run from `bench/`)

```
python _ng_spectra.py                                   # restoration spectra, dev only -> claude_ng_spectra.json
python _ng_kernels.py                                   # fitted/DoG kernels + responses -> claude_ng_kernels.json
python _ng_lsfit.py                                     # least-squares (global + hashed) kernels -> claude_ng_lsfit.json
python _ng_learn.py 1.2 300 e2r2 0 2                    # LPIPS-trained 5x5 kernel (seed 0) -> claude_ng_e2r2_kernel.json
python _ng_eval.py <dev|fh6_dev|val|bsds_val|splat_dev> research/claude_ng_<set>_<split>.json <a1|b1|b2|e2|e3|fast>
python _ng_summary.py g_mid 1.2,1.3 "P15 HQ" research/claude_ng_e3_{dev,val}.json -- E3
python _ng_checks.py <probes|hud|temporal> research/claude_ng_<check>.json
# held-out, once: test fh6_test dlss_test fresh indep
python _ng_eval.py <split> research/claude_ng_final_<split>.json final
python _ng_verdict.py; python _ng_competitors.py; python _ng_figure.py
python _time_variants.py research/claude_timing_ng1.json P15=../Acuity.fx NG1=experimental/AcuityNG1.fx
python _time_cs_bisect.py                               # W19 -> claude_timing_cs_bisect.json
```
NG1's kernel is `claude_ng_candidate_ng1.json` (e2r2 x 1.16). `_ng_learn.py` uses random crops with fixed seeds, but GPU nondeterminism may move the weights in the 4th decimal.

## P16 compute-path fix (W19)

```
python _time_cs_w19.py        # P11, P15 and the bisect copies, compute/temporal, 11 interleaved repeats
python _time_cs_w19_rep.py    # independent replicate, P15 vs CSab
python _equiv_gpu.py baselines/AcuityP15.fx research/claude_equiv_p16_vs_p15.json
python _equiv_gpu.py baselines/AcuityP15.fx research/claude_equiv_p16_vs_p15_compute.json compute
```

## P17 sharpening-quality research (2026-12-02; run from `bench/`)

```
python -c "import sys,p17_sets,_ng_eval;_ng_eval.main(sys.argv[1],sys.argv[2],sys.argv[3])" <split> research/claude_p17_<set>_<split>.json <set>
#   sets (p17_sets.py): sl d1 d2 d3 d4 d5 d6 sm sp spg val final; dev splits dev fh6_dev bsds_val, select val,
#   regression (final only, once): test fh6_test dlss_test fresh indep
python _p17_summ.py research/claude_p17_final_test.json "P16 HQ" 1.15,1.25 "P17c HQ" "D r3p2" "SPg1.0"
python _p17_verdict.py                                  # pre-registered criteria 1-3 -> claude_p17_verdict.json
python _p17_comp.py                                     # competitors at their own intensity -> claude_p17_competitors.json
python _p17_checks.py <probes|hud|temporal> research/claude_p17c_<check>.json final
python _p17_lines.py research/claude_p17c_lines.json
python _p17_oracle.py; python _p17_predict.py; python _p17_alloc.py   # allocation oracle / predictors (see their docstrings)
cmd /c gpu\build.bat                                    # gpurun with optional full-res passes
python _p17_parity.py experimental/AcuityP17a.fx research/claude_p17a_parity.json
python _p17c_parity.py experimental/AcuityP17c.fx research/claude_p17c_parity.json
python compile_matrix.py experimental/AcuityP17c.fx research/claude_p17c_compile.json
python warning_check.py experimental/AcuityP17c.fx research/claude_p17c_warning_check.json
python _time_variants.py research/claude_timing_p17c.json P16=../Acuity.fx P17a=experimental/AcuityP17a.fx P17c=experimental/AcuityP17c.fx
```
`python _time_p17c_split.py research/claude_timing_p17c_split.json P16=../Acuity.fx P17a=experimental/AcuityP17a.fx prepass=<copy of AcuityP17c.fx without the AcuityTangentBand call> P17c=experimental/AcuityP17c.fx` splits the HQ cost. `_p17c_parity.py` on an `ACUITY_TANGENT_EXACT=1` copy gives `claude_p17c_parity_exact.json`. P17d = `AcuityP17c.fx` with `ACUITY_LIMIT_GROW=0`.

D7 (cap; dev/val only): set `d7` on `dev fh6_dev val bsds_val`; `python _p17_checks.py hud research/claude_p17_d7_hud.json d7`; parity on a copy of `AcuityP17c.fx` prefixed with `#define ACUITY_LIMIT_GROW 0` and `#define ACUITY_TANGENT_CAP 125`: `python _p17c_parity.py <copy> research/claude_p17d_cap_parity.json d7`, and `python warning_check.py <copy> research/claude_p17d_cap_warning_check.json`.

D8–D10 (dev/val only): sets `d8 d8b d9 d10` with `python -c "import sys,p17_sets,_ng_eval;_ng_eval.main(sys.argv[1],sys.argv[2],sys.argv[3])" <split> research/claude_p17_<set>_<split>.json <set>` on `val dev fh6_dev bsds_val splat_dev`; summaries `python _p17_summ.py research/claude_p17_d10_<split>.json "P15 HQ" 1.15,1.25 "D7+D8 soft" "local D7+D8 soft"`; artefacts `python _p17_checks.py <hud|probes|temporal> research/claude_p17_<d9|d10>_<check>.json <d9|d10>`. Builds are copies of `AcuityP17c.fx` prefixed with `#define ACUITY_LIMIT_GROW 0`, `#define ACUITY_TANGENT_CAP 125`, `#define ACUITY_TANGENT_DETAIL 1` (P17e) and also `#define ACUITY_TANGENT_LOCAL 1` (P17f) or `2` (P17g, packed pre-pass; parity mode `d10`): `python _p17c_parity.py <copy> research/claude_p17<e|f>_parity.json <d9|d10>`, `warning_check.py` / `compile_matrix.py <copy> research/claude_p17<e|f>_<warning_check|compile>.json`, `python _time_variants.py research/claude_timing_p17<e|f>.json P16=../Acuity.fx ...`. RGA: `python _rti_baseline.py research/claude_rti_p17d_cap.json <P17d + cap copy> --jobs 4`.

SRGD fresh-data check (pre-registered in P17_RESEARCH.md): download the `val-540p.tar.gz` and `val-1080p.tar.gz` archives of SubwaySequencer, RealisticRendering, SunTemple and ASCTeuthisan from `huggingface.co/datasets/epishchik/SRGD` (`data/GameEngineData/<Scene>/`; SHA-256 = the files' LFS oids) and extract each to `bench/ext/srgd/<Scene>/val-<res>/`. `python srgd_data.py` (tile acceptance only), then `python -c "import p17_sets,_ng_eval;_ng_eval.main('srgd_test','research/claude_p17f_srgd_test.json','ffinal')"` and `python _p17_srgd_verdict.py`.

X1 screen: `python -c "import sys,p17_sets,_ng_eval;_ng_eval.main(sys.argv[1],sys.argv[2],'x1')" <split> research/claude_p17x_x1_<split>.json`. Arm data: download `nss/test/test_full_resolution_sample.safetensors` from `huggingface.co/datasets/Arm/neural-graphics-dataset` to `bench/ext/arm/nss_test/` (SHA-256 `75ba4530…`); `python arm_data.py` prints the TAAU tile acceptance (no method). NSS (pre-registered run, once): weights `nss_v1_0_1_high_fp32.pt` (SHA-256 `988530ba…`) to `bench/ext/nss_run/weights/`, ng-model-gym from GitHub commit `55b5b77d` in `bench/ext/nssenv`, config generated by that package to `bench/ext/nss_run/cfg/nss-v1_config.json`; `ext/nssenv/Scripts/python.exe _nss_run.py` (CPU, writes `ext/arm/nss_out`), then `python -c "import p17_sets,_ng_eval;_ng_eval.main('arm_nss','research/claude_p17h_arm_nss.json','sh')"` and `python _p17h_nss_verdict.py`. QRISP (pre-registered, once): extract the 1080p `DLSS2`, `FSR`, `Enhanced` and `CameraData` folders of the AbandonedSchool, SpaceShipDemo and SeaPort archives (7-Zip reads the split `.z01` + `.zip` sets) to `bench/ext/qrisp/`; `python qrisp_data.py` (acceptance and gate, no method); `python -c "import p17_sets,_ng_eval;_ng_eval.main('qrisp_test','research/claude_p17h_qrisp.json','sh')"`; `python _p17h_qrisp_verdict.py`. QRISP development cycle: sets `s1`, `f1`, `f2` on `qrisp_test arm_nss val dev fh6_dev bsds_val splat_dev srgd_test` → `research/claude_p17y_<set>_<split>.json`; `python _p17y_oracle.py research/claude_p17y_oracle_qrisp.json qrisp_test`; evidence table `python _p17y_evidence.py <out.json> "<cand1>,<cand2>" <files…>`. Y4 local selection (P16 vs D7, leave one set out): `python _p17y_select.py` → `research/claude_p17y_select.{json,log}`. J1/P17j (D7 faded by regional m): set `j1` on the same eight splits → `research/claude_p17y_j1_<split>.json`, then `python _p17y_evidence.py research/claude_p17y_evidence_j1.json "P17j a,P17j b,P17j c,D7 local" research/claude_p17y_j1_*.json`. E1 (shock filter): set `e1` on the eight splits → `research/claude_p17e_e1_<split>.json`; `python _p17y_evidence.py research/claude_p17y_evidence_e1.json "E1 k0.5,E1 k1,E1 k1 p1,E1 k1 cap1.25,E1 k1 s2" research/claude_p17e_e1_*.json`. M1: `python _p17m_multiframe.py research/claude_p17m_m1_qrisp.json 4 0.03 0.5` (and `… m1b … 2 0.015 0.5`; control `… bilat0.015 … 2 0.015 0.5 bilat`); global-translation variant `python _p17m_multiframe.py research/claude_p17m_m1g_qrisp.json 2 0.015 0.5 global`. B1: set `b1` on the eight splits → `research/claude_p17m_b1_<split>.json`. M2: `python _p17m_temporal.py research/claude_p17m_m2_qrisp.json 8`. DZ1: `python _p17d_depth.py` → `research/claude_p17d_dz1.{json,log}`. A1: `python _p17y_artifact_matched.py research/claude_p17y_artifact_<set>.json "<cands>" research/claude_p17y_<set>_<split>.json…` for sets j1 (`D7 local,P17j a`), sl (`SL r0.5,SL r1.0`), sp (`SP0.5,SP1.0`), f2 (`F2a,F2b,F2c,F2d`). L1: `python _p17l_learn.py A 600`, `python _p17l_learn.py B 600`; set `l1` with `L1_MODEL=A` on val/arm_nss/splat_dev/srgd_test and `L1_MODEL=B` on dev/fh6_dev/qrisp_test/bsds_val → `research/claude_p17l_l1_<split>.json`. GameIR (pre-registered, once): download `mini_dataset/test/GameIR-SR/GameIR-SR-000000.tar` from `huggingface.co/datasets/LLLebin/GameIR` to `bench/ext/gameir/GameIR-SR-test-000000.tar`; `python gameir_data.py` (acceptance only); `python -c "import sys,p17_sets,_ng_eval;_ng_eval.main(sys.argv[1],sys.argv[2],'gi')" gameir_test research/claude_p17g_gi_gameir_test.json`; `python _p17y_evidence.py research/claude_p17g_evidence_gameir.json "P17j a,D7 local,SL r1.0" research/claude_p17g_gi_gameir_test.json`; `python _p17y_artifact_matched.py research/claude_p17g_artifact_gameir.json "P17j a,D7 local,SL r1.0" research/claude_p17g_gi_gameir_test.json`. Cycle T/AB/IT: `python _p17ab_calib.py` (AB1 ramp from dev), then sets `t1`, `ab1`, `it1` on `qrisp_test arm_nss val dev fh6_dev bsds_val splat_dev srgd_test gameir_test` → `research/claude_p17t_<set>_<split>.json`; `python _p17y_evidence.py research/claude_p17t_evidence_<set>.json "<cands>" research/claude_p17t_<set>_*.json` (cands `T1 g0.75,T1 g1.5,T1 g2.2` / `AB1+,AB1-` / `IT2,IT3`); `python _p17y_artifact_matched.py research/claude_p17t_artifact_it1.json "IT2,IT3" research/claude_p17t_it1_*.json`. IS1: `python _p17is_select.py` (needs `claude_p17t_evidence_it1.json`). Y1 (diagnosis only): `python -c "import sys,p17_sets,_ng_eval;_ng_eval.main('arm_nss','research/claude_p17y_s1_arm_nss.json','s1')"`; `python _p17y_oracle.py research/claude_p17y_oracle_arm_nss.json`. IT2e: set `it2e` on the nine splits → `research/claude_p17t_it2e_<split>.json`. Oracles: `python _p17o_oracle_sel.py`, `python _p17o_best.py`, `python _p17o_bestfit.py "<cands>" <files…>`. Cycle PS: set `ps` on the nine splits → `research/claude_p17ps_ps_<split>.json`; `python _p17y_evidence.py research/claude_p17ps_evidence.json "P17h,P17s a,P17s b,P17s c" research/claude_p17ps_ps_*.json`. Fresh validation (once): GameIR mini train shard `mini_dataset/train/GameIR-SR/GameIR-SR-000000.tar` → `bench/ext/gameir_train/GameIR-SR-train-000000.tar`, `python gameir_data.py gameir_train`; QRISP training archives (owner-downloaded) — extract `QRISP/*/540p/{MipBiasMinus1Jittered,MipBiasMinus1,MotionVectorsMipBiasMinus1,CameraData}` and `QRISP/*/1080p/Enhanced` to `bench/ext/qrisp/`, `python qrisp_train_data.py calib` (conventions → `research/claude_p17fr_qrisp_train_calib.json`; jitter magnitude then set to 0.5 with the measured sign, see P17_RESEARCH.md), `python qrisp_train_data.py` (acceptance); then `python -c "import sys,p17_sets,_ng_eval;_ng_eval.main(sys.argv[1],sys.argv[2],'fr')" <gameir_train|qrisp_train> research/claude_p17fr_fr_<split>.json`; `python _p17fr_criterion.py research/claude_p17fr_criterion.json "P17h,P17s c" research/claude_p17fr_fr_gameir_train.json research/claude_p17fr_fr_qrisp_train.json`; evidence / artifact read-outs as above → `claude_p17fr_{evidence,artifact}.json`. Cycles LL / CH: sets `ll` / `ch` on `qrisp_test arm_nss val dev fh6_dev bsds_val splat_dev srgd_test gameir_test qrisp_train gameir_train` → `research/claude_p17{ll,ch}_{ll,ch}_<split>.json`; `python _p17_cycle_rule.py research/claude_p17ll_rule.json "LLt 0.03,LLt 0.06,LLt 0.12,LLb,LLt 0.06 +d" research/claude_p17ll_ll_*.json` and `python _p17_cycle_rule.py research/claude_p17ch_rule.json "CH 0.1,CH 0.25,CH 0.5" research/claude_p17ch_ch_*.json`. Cycles CB / CB2 / CB3: sets `cb`, `cb2`, `cb3` on the same 11 splits → `research/claude_p17{cb,cb2,cb3}_{cb,cb2,cb3}_<split>.json`; `python _p17_cycle_rule.py research/claude_p17cb3_rule.json "CB i,CB j,CB k" research/claude_p17cb3_cb3_*.json` (likewise `"CB a,CB b,CB c,CB d"` and `"CB e,CB f,CB g,CB h"`). Shader-feasible variants: sets `cbj3`, `cbj5` → `research/claude_p17cbj{3,5}_*`. CB j fresh validation (once): extract the same five folders of the floodedgroundsbridges, scifibase, scifibasenightstartstop, scifibasestartstop, suntemple, suntemplebush and suntemplelamps archives to `bench/ext/qrisp/`; `python qrisp_train_data.py dups qrisp_train2`; `python qrisp_train_data.py calib qrisp_train2` (then SunTempleBush's indeterminate MV scale set to 1, see P17_RESEARCH.md); `python qrisp_train_data.py qrisp_train2` (acceptance → `research/claude_p17cbv_qrisp_train2_accept.json`); `python -c "import sys,p17_sets,_ng_eval;_ng_eval.main('qrisp_train2','research/claude_p17cbv_cbv_qrisp_train2.json','cbv')"`; `python _p17cbv_criterion.py research/claude_p17cbv_criterion.json research/claude_p17cbv_cbv_qrisp_train2.json "CB j,CB j5"`.

Owner-brief checks (P17h): `python _p17h_hud_analysis.py research/claude_p17h_hud_analysis.json` (W16 deep dive). Compute pre-pass build P17h_cs = the P17h build plus `#define ACUITY_TANGENT_CS 1`. Checks: `python _p17c_parity.py ext/p17builds/AcuityP17h_cs.fx research/claude_p17h_cs_parity.json s2`; `python _p17h_soft_parity.py ext/p17builds/AcuityP17h_cs.fx ext/p17builds/AcuityP17g.fx research/claude_p17h_cs_soft_parity.json`; `python compile_matrix.py ext/p17builds/AcuityP17h_cs.fx research/claude_p17h_cs_compile.json`; `python warning_check.py ext/p17builds/AcuityP17h_cs.fx research/claude_p17h_cs_warning_check.json`. Timing: `python _time_variants.py research/claude_timing_p17h_cs.json P16=../Acuity.fx P17h=ext/p17builds/AcuityP17h.fx P17h_cs=ext/p17builds/AcuityP17h_cs.fx`. Split: `python _time_p17c_split.py research/claude_timing_p17h_cs_split.json P16=../Acuity.fx prepass_cs=<P17h_cs without the two main-pass tangent calls> P17h=… P17h_cs=…`.

S cycle (P17h; SRGD dev = `srgd_test`): sets `s1 s2 sh` in `p17_sets.py`, e.g. `python -c "import sys,p17_sets,_ng_eval;_ng_eval.main(sys.argv[1],sys.argv[2],'s2')" <srgd_test|val|dev|fh6_dev|bsds_val|splat_dev> research/claude_p17s_s2_<split>.json`; artefacts `python _p17_checks.py <hud|probes|temporal> research/claude_p17s_s2_<check>.json s2`. Build P17h = `AcuityP17c.fx` prefixed with the P17g defines plus `#define ACUITY_TANGENT_DETAIL_FADE 1`; `python _p17c_parity.py <P17h> research/claude_p17h_parity.json s2`, `python _p17h_soft_parity.py <P17h> <P17g> research/claude_p17h_soft_parity.json`, `compile_matrix.py` / `warning_check.py`, `python _time_variants.py research/claude_timing_p17h.json P16=../Acuity.fx P17g=<P17g> P17h=<P17h>`. Held-out (once): `python srgd_data.py srgd_holdout`, then `_ng_eval.main('srgd_holdout','research/claude_p17h_srgd_holdout.json','sh')` and `python _p17_srgd_verdict.py research/claude_p17h_srgd_holdout.json research/claude_p17h_srgd_holdout_verdict.json "P17h HQ" 0.5`.
