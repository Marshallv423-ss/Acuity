# Acuity: ReShade detail-restoration shader

The deliverable is [Acuity.fx](Acuity.fx), a single ReShade FX effect with three tiers: HQ (default), Fast (`ACUITY_FAST=1`) and Lite (`ACUITY_FAST=2`), plus optional compute-based temporal history and regional strength and noise floor (`ACUITY_ADAPTIVE`, default 1; `=0` gives fixed strength). Everything else is research and benchmark infrastructure under `bench/`. There is no git repository; record shader SHA-256s in STATUS.md.

## Read first

1. [bench/research/STATUS.md](bench/research/STATUS.md): current state, unvalidated changes, baselines to beat, user requirements, ordered next steps.
2. Then only what the task needs:
   - [RESEARCH_PHASE3.md](bench/research/RESEARCH_PHASE3.md): latest findings (oracle analysis, frame-adaptive design, validation plan).
   - [ENGINEERING.md](bench/research/ENGINEERING.md): shader code map, mandatory change pipeline, GPU harness, pitfalls, in-game install path.
   - [METHOD.md](bench/research/METHOD.md): algorithm and maths of the shipping shader.
   - [RESULTS_CLAUDE.md](bench/research/RESULTS_CLAUDE.md): current held-out results (spatial, probes, motion, timing, dominance, rendered).
   - [README.md (research log)](bench/research/README.md): experiment history, including the measured-and-rejected ideas. Check it before retrying an idea.
   - [REPRODUCE.md](bench/research/REPRODUCE.md): exact benchmark commands.
   - [RESULTS.md](bench/research/RESULTS.md): Codex's frozen evaluation (reference only).
   - [README.md (user-facing)](README.md): install, settings, presets, timing table. Keep it consistent with the results.

## Rules

- **Never fabricate or extrapolate results.** Report only what a run produced, and state skipped steps.
- Data discipline:
  - Fit on BSDS **train** and select on **val**. Run **test** once, after freezing.
  - Independent checks use new degradations on Kodak/Urban100; the frozen set is `bench/indep_data.py`.
  - Never overwrite Codex's frozen files (`evaluation_lock.json`, `test_*.json`, `validation_*.json`, `RESULTS.md`, `reference/*.fx`). New results go in new `claude_*` files.
- After any shader edit, run the full pipeline in ENGINEERING.md: mirror (`candidate_ref.py`) → GPU parity → compile matrix → `warning_check.py` (0 warnings) → timing. Then update the SHA in STATUS.md.
- Edit `.fx` files only with the Edit or Write tools. Heredoc escapes corrupted the `\0` in `ui_items` once.
- Goal quality criteria: genuine information (detail/low-detail RMSE, texture_db → 0, frequency bands), not just LPIPS or the composite. Keep halos, overshoot and noise gain at or below current levels. Never reduce heavy-preset sharpening to hide artifacts; fix them algorithmically.
- Be concise; the user values low token use.

- Maintain STATUS.md as the authoritative development checkpoint. Update it after significant experiments, implementation changes, validation runs, and research milestones. Keep it concise and self-contained. At session startup, read STATUS.md first and retrieve supporting documentation on demand. Never exhaustively reload the research history.

## Environment

Windows 11 and an RTX 5070. Python 3.12 with CUDA torch, `lpips`, `pytorch_msssim` and DISTS (`bench/ext/metrics`). MSVC and the Windows SDK `fxc` are installed. ReShade's compiler is `bench/build/reshadefxc.exe`, and the D3D11 runner is `bench/gpu/gpurun.exe`. Run scripts from `bench/`. Datasets: BSDS500 (prepared splits), `bench/ext/kodak`, `bench/ext/urban100`, CGVQD. Competitor sources are pinned under `bench/ext`.

Superseded handoff notes ([CLAUDE_CONTINUATION.md](CLAUDE_CONTINUATION.md), [CODEX_CONTINUATION.md](CODEX_CONTINUATION.md)) only point here.
