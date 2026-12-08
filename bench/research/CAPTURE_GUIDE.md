# Fresh capture guide (for the P17h promotion run)

The one remaining validation of P17h against P16 needs real temporal-upscaler output paired with a native reference of the **same frame**. No public set provides this for DLSS/FSR/XeSS that Acuity has not already used (see STATUS.md). The earlier Dawnwalker set (`dlss_data.py`) is spent. These captures are fresh evaluation data. They are used once, under criteria written before they are loaded.

## What to capture

- **Pairs:** for each scene, one shot with the upscaler (input) and one with native anti-aliasing (reference), from exactly the same camera position and the same moment.
  - DLSS: Quality or Balanced vs **DLAA**.
  - FSR 3.1/4: Quality or Balanced vs **FSR Native AA**, or the game's native TAA.
  - XeSS: Quality or Balanced vs **XeSS Native AA**, or the game's native TAA.
- **Amount:** at least 2 games (3 is better), at least 1 upscaler each, at least 8 scenes per game/upscaler. A mix of foliage, architecture or geometry, distant detail, faces or characters, and some low light. More scenes beat more upscaler modes.
- **Static frames:** stand still, or use photo mode or pause. Wait 2–3 s after each settings change so the temporal history settles. Avoid wind, water, particles, crowds and moving vehicles in the frame. These move between the two shots and the alignment rule discards those tiles (Dawnwalker kept 35 of 48).
- **Same everything else:** resolution (1440p or 4K), the game's own sharpening **off** (or 0), frame generation **off**, motion blur, film grain and chromatic aberration **off**, dynamic resolution **off**, and the same graphics preset in both shots.
- **HUD:** hide the HUD if the game allows it. If not, it is fine: the loader crops the scene region.

## How to capture

- **ReShade with Acuity disabled or removed**, and `SaveBeforeShot` on, as for Dawnwalker. The **Before** PNG is the game's own output. Lossless PNG only, never JPEG or video.
- Alternatively, any lossless screenshot of the game's output with no post effects.

## Where to put it

`bench/research/ingame/<game>/<upscaler>/` for the upscaler shots and `bench/research/ingame/<game>/native/` for the references. The folder is local and not tracked. Write the pairing in a short `pairs.txt` (`upscaler shot → native shot`), or name the files so the pairs are obvious, plus one line with the game, resolution, upscaler version and modes.

## What happens next (no other owner action needed)

1. A loader like `dlss_data.py` aligns each 512² tile (shift ≤ 1 px, low-pass RMSE ≤ 6 codes).
2. Its acceptance report is run before any method.
3. The criteria are written into P17_RESEARCH.md before the run.
4. P16 vs P17h is run once at matched intensity.

## Public alternatives that need the owner's action

- **QRISP: downloaded by the owner and used once (2026-12-02)** for the pre-registered P17h run (not supported; P17_RESEARCH.md). Its test scenes are now spent for evaluation. Earlier note: - **QRISP** (Qualcomm, research licence): Unity scenes with DLSS 2.2 (2×) and FSR 1.2 outputs on the evaluation frames, and a supersampled 1080p reference (2160p MSAA 8× downsized). Downloading requires accepting Qualcomm's research licence on its download page; only the owner can accept it. The files are multi-part per-scene archives, size not stated. Only the test scenes (AbandonedSchool, SpaceShipDemo, Seaport) would be needed. This is the closest public match. DLSS 2.2 and FSR 1.2 are older than current versions.
- **Arm Neural Graphics Dataset: downloaded 2026-12-02 with the owner's approval** (`bench/ext/arm/`, `arm_data.py`). Acuity's own textbook temporal upsampler makes soft output from it (regional m 1.1–1.4, not the 0.5–1.1 of real DLSS/FSR), so no sharpener has been run on it yet. Realistic input needs Arm's NSS, through `ng-model-gym` 0.4.0 in a separate virtual environment: about 25 pinned packages including torch 2.11 (CPU build on Windows, 109 MiB), ExecuTorch, slangtorch and TOSA tools, about 200–300 MiB. Whether it runs on Windows is not yet known. This needs the owner's approval. **Installed 2026-12-02 with the owner's approval** in `bench/ext/nssenv` (ignored): 2.16 GiB on disk, far more than the 200–300 MiB estimate, because of transitive packages. Release 0.4.0 runs NSS's pre/post-processing only through Slang kernels, which need CUDA and a CUDA toolkit (none installed). The PyTorch processing backend exists only on the GitHub main branch (commit `55b5b77d`, 2026-10-30). Still needed, each with the owner's approval: the pretrained weights (`nss_v1_0_1_high_fp32.pt`, 0.6 MB, Arm's HF model repo), plus either the main-branch package or a CUDA toolkit. **Done 2026-12-02 (owner-approved):** weights downloaded (SHA matches the LFS oid), main-branch package installed, NSS runs on CPU with the PyTorch backend (`_nss_run.py`). Its output was used once for the pre-registered P17h run (not supported; P17_RESEARCH.md). The Bistro scene is now spent for evaluation. `bench/ext/nssenv` (2.16 GiB) can be deleted by the owner if no further NSS work is planned. Earlier note:
- **Arm Neural Graphics Dataset** (Hugging Face `Arm/neural-graphics-dataset`, Arm AI Model Community License): one Unreal Bistro test sequence (`nss/test`, 2.6 GiB) with jittered low-resolution colour, motion vectors and a high-resolution reference. Acuity could run Arm's published neural temporal upscaler (NSS) on it, which is real temporal-upscaler output, but only one scene. It also needs Arm's model tooling installed. Both downloads need the owner's approval, and the licence should be read first.
