> Superseded and historical: this was Codex's handoff prompt; its SHA and state are out of date. Start from [CLAUDE.md](CLAUDE.md) and [bench/research/STATUS.md](bench/research/STATUS.md).

# Continuation prompt for Claude

Continue the Acuity ReShade restoration project in `E:\sharpening`. Read `C:\Users\mrytm\.codex\AGENTS.md`, any applicable project instructions, and the full user objective at `C:\Users\mrytm\.codex\attachments\dda6483e-734e-4ea7-bc34-27f8cabeca89\pasted-text-1.txt` before starting. The objective calls for a practical restoration shader and a measured comparison against the original Acuity, AMD RCAS and CAS, NVIDIA NIS, LumaSharpen, and AdaptiveSharpen.

## Starting point

- `E:\sharpening\Acuity.fx` is the shipping shader and matches the frozen candidate byte-for-byte. Its SHA-256 is `84e78d863a93f29aaf35b8c5cfcb1ecb247ede5ba812ea7cba81292b67a5ed99`. The archived original is `E:\sharpening\bench\reference\AcuityOriginal.fx` with SHA-256 `2357085fb39e0ba3b6f6efe80de99fef19354b186d8cee68d55f079cb63392a5`. The workspace has no top-level Git repository.
- HQ is the default spatial mode. It uses a 21-texel slope-overlap estimator. `ACUITY_FAST=1` selects the separately fitted 13-texel estimator. Both start at strength 0.80 and fine-pattern protection 0.73. `ACUITY_TEMPORAL=1` enables optional two-pass correction history with neighborhood rejection, frame-time weighting and reset tags. The original used three temporal passes.
- Start with `E:\sharpening\bench\research\README.md` for experiments and failures, `METHOD.md` in that directory for the design, and `REPRODUCE.md` for exact commands. `evaluation_lock.json` records the shader, shortlist and evaluation protocol frozen before opening the holdout. `validation_shortlist_roles.json` identifies each comparator’s default, training-selected, matched-gain and specialist settings.
- The historical measurements were reproduced. The old CAS benchmark used a code-value mirror, whereas the shipped ReShade CAS uses a linear view. The current benchmark executes the actual shipped/vendor shaders and reports SDK CAS and ReShade CAS separately. Three spatial ablation cycles and two temporal development studies are saved under `bench\research`.

## Verified evidence

- The shipping file passed 112 spatial D3D11 parity cases and five two-pass sequences, covering SDR, scRGB, PQ and HLG. All 48,180 sampled SDR alpha codes were preserved. A comparison of binary floats differed by at most 5.96e−8 because of UNORM decoding. Compilation generated 128 artifacts without diagnostics across D3D10, D3D11/12, OpenGL and Vulkan. The runtime measurements were on D3D11.
- RTX 5070 full-technique times at 4K were 0.174 ms Fast, 0.230 ms HQ, 0.392 ms Fast temporal and 0.486 ms HQ temporal. The original measured 0.102 ms spatial and 0.346 ms temporal. See `gpu_timing.json` for 1080p, 1440p and 4K timestamps and benchmark settings.
- The motion run completed 33 cases across 30, 60 and 120 FPS, with five diagnostic videos in `bench\research\motion`. At 60 FPS HQ temporal reduced mean motion-compensated flicker from 17.488 to 16.830 versus HQ spatial, about 3.8%. Fast pans showed little gain. Track spatial quality and cost alongside flicker when evaluating history changes.
- The CGVQD run completed 20 aligned rendered pairs. Across 12 XeSS pairs, mean LPIPS was 0.0678 for input, 0.0661 for HQ and 0.0639 for the training-selected RCAS setting. Mushroom favored unfiltered input at every tested scale. Some Park and Street configurations improved with HQ. Keep these caveats visible.
- The synthetic holdout uses 48 distinct BSDS500 originals × 23 input variants × 40 frozen settings. Each finished setting is committed to `bench\research\test_spatial.json`. `test_probes.json` has all 40 settings. Full-frame figures, per-pixel crops and correction/confidence maps are under `bench\research\figures`. `selection.json` records the exact panel configurations and the worst-case selections.

## Resume and close out

1. Inspect the checkpoint below and the current files. Confirm the exact 40-setting set in `test_spatial.json` against `validation_shortlist.json`. If the run is incomplete and no copy of `benchmark_spatial.py` is still executing, resume it with the command below. The script skips completed settings.
2. If the report and per-variant CSV are missing or stale, generate them from the existing measurements. Verify the figures and clips and reconcile the installation README with the finished results.
3. Report each comparison at its recorded setting. Distinguish tested Pareto improvements from faster competitors, individual LPIPS wins, and scene-specific regressions. Keep runtime and compile-only coverage separate. The original remains stronger on some aliasing inputs, and external XeSS and adaptive-shading results are mixed.
4. If further work is requested, prioritize the failures on aliasing and already-close rendered frames, GPU cost, and fast-pan behavior. Use new development data and a fresh holdout for new tuning. The existing BSDS and CGVQD holdouts now serve as frozen reference evidence.

```powershell
Set-Location -LiteralPath 'E:\sharpening\bench'
python -u benchmark_spatial.py --split test --count 48 --selected research/validation_shortlist.json --output research/test_spatial.json
python report_restoration.py --directory research
```

Use the first command only for an incomplete run. `test_spatial_summary.json` is written after the remaining settings finish. `report_restoration.py` produces `RESULTS.md`, `test_statistics.csv`, and `figures\pareto_4k.png`. The evaluation shader and configurations are frozen. The motion and rendered harness fixes changed a Windows progress message and a CGVQD archive member path.

## Handoff checkpoint

All 40 spatial settings finished and the report export succeeded. Start with `E:\sharpening\bench\research\RESULTS.md`. The frozen HQ default scored 0.7116 on the held-out composite versus 0.7274 for the training-selected original. HQ improved blur, upscale and noise LPIPS against that operating point. The original scored better on the aliasing probe. The per-variant CSV, Pareto plot, comparison crops, five motion clips and source-level JSON are saved. The next work is review and targeted follow-up on the measured weak cases, using fresh data before changing production settings.
