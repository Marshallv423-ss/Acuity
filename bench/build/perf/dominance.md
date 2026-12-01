## Per-family dominance over every competitor setting (held-out test)

Codex's frozen shortlist contains 29 competitor settings: defaults, training-selected, gain-matched and specialist settings of CAS (AMD and ReShade), RCAS, NIS, LumaSharpen and AdaptiveSharpen. For each one, I looked for Acuity settings that are at least as good in all five families (sharp-image change, blur, upscale, noise, alias LPIPS) and strictly better in one.

Acuity settings came from a strength grid of HQ, Fast and Lite, selected on validation, where every competitor setting was dominated. A minimal covering set was then run once on the test split: HQ at 0.2, 0.3 and 0.5, Lite at 1.0 and 1.5, plus the earlier default and matched runs.

- **28 of 29 competitor settings are dominated on the test split in all five families.** This includes NIS 0.5, whose aliasing score beats the defaults; Lite 1.5 dominates it.
- **The remaining setting, RCAS 1.5 + denoise, is a statistical tie on sharp images.** It barely sharpens. Acuity HQ 0.3 changes sharp images by 0.0040 vs 0.0038, with a paired 95% interval of −0.0006 to +0.0008 that includes zero. HQ 0.3 is significantly better on blur (−0.0053 to −0.0075), upscale (−0.0085 to −0.0112), noise (−0.0109 to −0.0143) and alias (−0.0085 to −0.0106).

So for every competitor configuration tested, an Acuity setting is better or statistically tied on every degradation family. [claude_dominance_test.json](claude_dominance_test.json) · [validation search](claude_dominance_val.json) · [covering run](claude_test_cover.json)

