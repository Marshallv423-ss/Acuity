# Acuity: ReShade detail-restoration shader (agent instructions)

Shared instructions for Codex and other agents. [CLAUDE.md](CLAUDE.md) carries the same rules for Claude Code; keep the two in sync.

The deliverable is [Acuity.fx](Acuity.fx), a single ReShade FX effect with three tiers: HQ (default), Fast (`ACUITY_FAST=1`) and Lite (`ACUITY_FAST=2`), plus compute-based temporal history (`ACUITY_TEMPORAL`, default 1 since P20 where supported) and regional strength and noise floor (`ACUITY_ADAPTIVE`, default 1; `=0` gives fixed strength). Since P17, HQ with regional adaptation adds edge-directed terms from one full-resolution pre-pass (`ACUITY_TANGENT`, default 1; `=0` is P16 bit-exact outside scRGB on the pixel and compute paths); since P18 also on the compute and temporal paths. P19 adds a chroma-preserving scRGB apply and grain support for the chroma term and a temporal history match covering the 1 px diagonals and 3 px cross. P20 makes temporal history the default, lets it follow a growing correction, and reads the 3 px cross from shared memory. P21 caps the HQ thin-peak allowance by a blurred-line model (`ACUITY_PEAK_CEILING`, default 1; `=0` is P20 bit-exact) and skips inactive tangent-detail fetches. The P22 cycle (in progress) has so far added a logarithmic scRGB working-luma tail above 80 nits (`ACUITY_SCRGB_TAIL`, default 1; `=0` is P21 bit-exact; SDR, HDR10 and HLG unchanged; snapshot `bench/experimental/AcuityP22a.fx`). Frozen baselines: P16, P17, P18, P19, P20 and P21 in `bench/baselines/`. Everything else is research and benchmark infrastructure under `bench/`. The project lives in `E:\sharpening\Acuity`, a Git repository published at https://github.com/Marshallv423-ss/Acuity. Record shader SHA-256s in STATUS.md and user-visible changes in [CHANGELOG.md](CHANGELOG.md).

## Read first

1. [bench/research/STATUS.md](bench/research/STATUS.md): current state, unvalidated changes, baselines to beat, user requirements, ordered next steps.
2. [bench/research/WEAKNESSES.md](bench/research/WEAKNESSES.md): the living weakness register. Update it every milestone; close an entry only on a measured fix or a documented limit.
3. Then only what the task needs:
   - [NG_RESEARCH.md](bench/research/NG_RESEARCH.md): the next-generation architecture cycle (2026-12-02): information limits, the rejected and promising candidates, the pre-registered acceptance criteria. Experimental shaders live in `bench/experimental/` and frozen baselines in `bench/baselines/` (P15 = `AcuityP15.fx`). Never use Git branches for experiments. Every real-render set with a reference has been used, so a new promotion needs fresh data.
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
- Goal quality criteria: genuine information (detail/low-detail RMSE, texture_db → 0, frequency bands), not just LPIPS or the composite. Never reduce heavy-preset sharpening to hide artifacts; fix them algorithmically.
- Acceptance (revised 2026-12-10 at the owner's explicit authorization; replaces "keep halos, overshoot and noise gain at or below current levels"): judge the **totality of evidence** on overall restoration quality, not per-metric non-regression.
  - Primary domain: real-time gameplay (native, TAA, temporal and spatial upscaling, HDR). Photographs and splats test generalization; a marginal loss there is not an automatic veto.
  - Compare at equal Strength and at several matched-intensity measures; report absolute and relative errors, per-scene distributions, worst cases, affected-pixel fractions, repeatability and temporal sequences.
  - No single metric (LPIPS, DISTS, SSIM, PSNR, overshoot, noise gain) is an absolute veto. A regression is weighed by its absolute size, visibility, spatial distribution, frequency and severity; resolve conflicting metrics by finding what each measures instead of picking the favourable one.
  - Overshoot, ringing, grain amplification, ghosting, colour accuracy, texture preservation and temporal stability stay quality objectives. Reject meaningful halos, ringing, ghosting, noise amplification, texture loss, colour errors or impractical cost; a minor, understood, perceptually insignificant regression may be accepted when meaningful gains outweigh it, and must be documented.
  - Pre-register held-out criteria and never change them after seeing the results. Failed candidates are redesigned, not re-promoted unchanged under the new rules.
- Be concise; the user values low token use.

- Maintain STATUS.md as the authoritative development checkpoint. Update it after significant experiments, implementation changes, validation runs, and research milestones. Keep it concise and self-contained. At session startup, read STATUS.md first and retrieve supporting documentation on demand. Never exhaustively reload the research history.

## Optimization tools (permanent; shared with AGENTS.md)

For every shader optimization or cost claim, use the tools in [bench/research/TOOLS.md](bench/research/TOOLS.md) (all under the ignored `bench/ext/`; rebuild with `bench/build_rti.bat`):
- **RTI fxstat + AMD RGA** (`bench/_rti_baseline.py out.json [fx]`): save a baseline before editing; judge on RDNA ISA (COST = VALU + 3·TRANS, VMEM, VGPRs, scratch), not SPIR-V/DXBC counts; measure performance mode and normal mode (`--no-performance-mode`).
- **reshadefx-optimization skill** (`.claude/skills/reshadefx-optimization/SKILL.md`): follow its measure → equivalence → compile workflow. Its Git/delivery steps are overridden by the Git boundaries below.
- **SweetOpt** (`sopt-fx`, GPL, tool only): suggestions are hypotheses; never copy its code into Acuity.fx (MIT). Reject rewrites that rely on narrowed input ranges.
- **Equivalence:** numpy sweep for each algebraic rewrite, plus `bench/_equiv_gpu.py candidate.fx` on real frames (max |diff| in codes).
- **Real GPU timing is mandatory:** `bench/_time_variants.py` (interleaved, normal mode; `ACUITY_PERF_MODE=1` for performance mode) and `bench/_time_breakdown.py` (per-pass cost). Keep a change only if it is faster on the RTX 5070, not just cheaper in ISA.

## Validation tiers and test orchestration (permanent; shared with AGENTS.md)

Validation effort must match how promising a change is. Never start a run longer than ~10 minutes without first checking whether a compile-equivalent result already exists.

**Tier 1, screening** (every idea):
- Python mirror only (`candidate_ref.py` toggles, `_ng_eval.py` sets) on train/dev data, with matched-intensity summaries (`_p17_summ.py`) and the cheap probes.
- No shader build, no RGA.

**Tier 2, targeted** (ideas that survive screening):
- Implement the shader in `bench/experimental/`.
- Run GPU parity against the mirror, then `compile_matrix.py` and `warning_check.py` (parallel, about 1 minute each).
- Time the default paths with `_time_variants.py`.
- Run artefact checks on dev and selection on val.

**Tier 3, comprehensive** (frozen finalists and production candidates only):
- Full RTI/RGA sweep (`_rti_baseline.py`).
- Full and Performance Mode timing.
- The one-time held-out or fresh-data evaluation under pre-registered criteria.

**Reuse by compiler output, never by source text.** Removing comments or whitespace does not prove two shaders are equivalent.
- `_rti_baseline.py` caches each RGA run under the SHA-256 of the SPIR-V fxstat generates for that configuration (`fxstat --dump`, the bytes it hands to RGA), plus the fxstat binary hash and version, the RGA version, the ASIC and the flags.
- The cache lives in `bench/ext/rti-cache/` (machine-specific, ignored). Import earlier results with `--seed old.json`.
- Every result still records the exact source SHA-256.

**Long runs:**
- Run in the background and write results incrementally; rerunning the same command resumes from the cache.
- Use `--jobs` for parallel work, `--timeout` (per call, one retry), and the live progress/ETA lines.
- `compile_matrix.py` and `warning_check.py` run configurations in parallel by default; the optional third argument is the job count, and `1` gives a serial run. Their output is identical to the serial run.
- Do not rebuild the D3D11 harness (`bench/gpu/gpurun.exe`) while GPU jobs are using it.

**External tools are only invoked.** Never modify, rebuild, fork or reimplement RTI, SweetOpt, RGA or the ReShade compiler. Improvements belong in Acuity's own wrappers and orchestration scripts.

**Proportion.** Infrastructure work serves the main objective, sharpening quality. Keep it minimal.

## Repository maintenance (permanent; shared with AGENTS.md)

Maintain the repository as part of every development cycle, without being asked:
- Keep README.md, CHANGELOG.md, STATUS.md, CLAUDE.md, AGENTS.md, the research docs, install/config docs, licensing and attribution consistent with the shipping shader. Do not overstate quality, speed, compatibility or validation coverage. Separate stable, experimental, measured and theoretical.
- Keep `.gitignore` current whenever new data, dependencies or generated files appear. Ignore datasets, `bench/ext/`, environments, caches, archives, weights, binaries, raw captures, machine-specific config and secrets. Keep the shader, reference shaders (where licences permit), scripts, essential results, research docs and licences. Do not blanket-ignore JSON, CSV, images or logs; decide per category.
- Size budget: tracked tree under ~100 MB where practical. Warn on files over 10 MiB; never let a file of 100 MiB or more into a commit. Watch cumulative history growth. No Git LFS or paid GitHub features without explicit authorization. Never delete local research data to save repository space. `.gitignore` does not untrack committed files: report such files and recommend remediation, but do not rewrite history or stage removals.
- Safeguards: run `python tools/repo_audit.py` after significant changes. Hooks live in `.githooks/` (enabled with `git config core.hooksPath .githooks`); never disable or bypass them.
- End of each milestone: summary, justification, benchmarks, regressions/limitations, performance, shader status, next priorities, doc changes, audit results, a suggested commit title and description, release notes when warranted, and confirmation that no unauthorized Git operations were performed.

## Git authorization boundaries (mandatory)

The user alone commits and publishes, through GitHub Desktop or GitHub.
- **Allowed:** inspect status, diffs, history, tracked and ignored files, branches and configuration; edit local files, docs, `.gitignore`, audit scripts and hooks.
- **Never, without explicit authorization for that specific action:** `git add`/staging, commit, amend, push, pull, fetch-and-merge, create/switch/delete branches or tags, releases, history rewrites, reset, force-push, stash, discard changes (`checkout --`, `restore`, `clean`), `gc`/`prune`, remote changes, visibility changes, repository deletion, or any other remote GitHub operation.
- Maintenance permission is not commit permission. If an out-of-bounds operation becomes necessary, explain why and ask.

## Environment

Windows 11 and an RTX 5070. Python 3.12 with CUDA torch, `lpips`, `pytorch_msssim` and DISTS (`bench/ext/metrics`). MSVC and the Windows SDK `fxc` are installed. ReShade's compiler is `bench/build/reshadefxc.exe`, and the D3D11 runner is `bench/gpu/gpurun.exe`. Run scripts from `bench/`. Datasets: BSDS500 (prepared splits), `bench/ext/kodak`, `bench/ext/urban100`, CGVQD. Competitor sources are pinned under `bench/ext`.

Superseded handoff notes ([CLAUDE_CONTINUATION.md](CLAUDE_CONTINUATION.md), [CODEX_CONTINUATION.md](CODEX_CONTINUATION.md)) only point here.
