## Rendered game footage (Intel CGVQD, 20 aligned pairs, rerun for this revision)

Competitors use Codex's training-selected settings. Acuity HQ 0.4 and Lite 0.5 are the preservation-matched settings chosen on BSDS validation; they were not tuned on this footage. LPIPS is lower-is-better.

| Category | Input | Best Acuity | Best competitor | Notes |
|---|---:|---:|---:|---|
| XeSS input scale (12) | 0.0678 | **0.0623** (HQ 0.4) | 0.0639 (RCAS, ReShade CAS) | Default HQ 0.0653, Fast 0.0649. XeSS output is already sharp, so lighter strength wins. |
| Path-tracing samples per pixel (4) | 0.1297 | **0.1212** (HQ default) | 0.1231 (RCAS) | Lite 0.1214, Fast 0.1218. |
| Adaptive shading budget (4) | **0.1300** | 0.1320 (HQ 0.4) | 0.1349 (ReShade CAS) | No filter beats unfiltered input; these artifacts are not blur. Acuity does the least harm. |

In every category the best-scoring filter is an Acuity setting. Across all 20 pairs at defaults, Acuity Fast (0.0899) is level with RCAS and ReShade CAS (0.0900). For already-sharp game output such as XeSS, use HQ around strength 0.4. [claude_test_rendered.json](claude_test_rendered.json) · [matched settings](claude_test_rendered_matched.json)

