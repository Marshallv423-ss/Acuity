# Acuity: ReShade detail-restoration shader (agent instructions)

Shared instructions for Codex and other agents. [CLAUDE.md](CLAUDE.md) carries the same rules for Claude Code; keep the two in sync.

The deliverable is [Acuity.fx](Acuity.fx), a single ReShade FX effect with three tiers: HQ (default), Fast (`ACUITY_FAST=1`) and Lite (`ACUITY_FAST=2`), plus optional compute-based temporal history and regional strength and noise floor (`ACUITY_ADAPTIVE`, default 1; `=0` gives fixed strength). Everything else is research and benchmark infrastructure under `bench/`. The project lives in `E:\sharpening\Acuity`, a Git repository published at https://github.com/Marshallv423-ss/Acuity. Record shader SHA-256s in STATUS.md and user-visible changes in [CHANGELOG.md](CHANGELOG.md).

## Read first

1. [bench/research/STATUS.md](bench/research/STATUS.md): current state, unvalidated changes, baselines to beat, user requirements, ordered next steps.
2. [bench/research/WEAKNESSES.md](bench/research/WEAKNESSES.md): the living weakness register. Update it every milestone; close an entry only on a measured fix or a documented limit.
3. Then only what the task needs:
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

## Optimization tools (permanent; shared with AGENTS.md)

For every shader optimization or cost claim, use the tools in [bench/research/TOOLS.md](bench/research/TOOLS.md) (all under the ignored `bench/ext/`; rebuild with `bench/build_rti.bat`):
- **RTI fxstat + AMD RGA** (`bench/_rti_baseline.py out.json [fx]`): save a baseline before editing; judge on RDNA ISA (COST = VALU + 3·TRANS, VMEM, VGPRs, scratch), not SPIR-V/DXBC counts; measure performance mode and normal mode (`--no-performance-mode`).
- **reshadefx-optimization skill** (`.claude/skills/reshadefx-optimization/SKILL.md`): follow its measure → equivalence → compile workflow. Its Git/delivery steps are overridden by the Git boundaries below.
- **SweetOpt** (`sopt-fx`, GPL, tool only): suggestions are hypotheses; never copy its code into Acuity.fx (MIT). Reject rewrites that rely on narrowed input ranges.
- **Equivalence:** numpy sweep for each algebraic rewrite, plus `bench/_equiv_gpu.py candidate.fx` on real frames (max |diff| in codes).
- **Real GPU timing is mandatory:** `bench/_time_variants.py` (interleaved, normal mode; `ACUITY_PERF_MODE=1` for performance mode) and `bench/_time_breakdown.py` (per-pass cost). Keep a change only if it is faster on the RTX 5070, not just cheaper in ISA.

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
