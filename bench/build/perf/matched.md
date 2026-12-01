
## Matched sharp-image preservation (held-out test)

RCAS with denoise and half-strength ReShade CAS change already-sharp images less than Acuity's defaults do, because they sharpen less overall. To compare at equal preservation, Acuity strengths were chosen on validation to match their sharp-image LPIPS, then checked once on the test split.

| Setting | Sharp ↓ | Blur ↓ | Upscale ↓ | Noise ↓ | Alias ↓ | Composite ↓ |
|---|---:|---:|---:|---:|---:|---:|
| ReShade CAS 0.0/0.5 | 0.0076 | 0.1369 | 0.1193 | 0.1761 | 0.2124 | 0.7795 |
| RCAS 1.0 + denoise | 0.0087 | 0.1340 | 0.1166 | 0.1733 | 0.2112 | 0.7719 |
| **Acuity Lite 0.5** | **0.0070** | **0.1288** | **0.1082** | **0.1590** | **0.1892** | **0.7407** |
| **Acuity HQ 0.4** | **0.0067** | **0.1289** | **0.1067** | **0.1578** | **0.1995** | **0.7339** |
| Acuity Lite 0.6 | 0.0097 | 0.1236 | 0.1029 | 0.1555 | 0.1838 | 0.7354 |
| Acuity HQ 0.5 | 0.0099 | 0.1226 | 0.1000 | 0.1528 | 0.1952 | 0.7240 |

Lite 0.5 and HQ 0.4 change sharp images less than both competitors and restore more in every degradation family, so they dominate them outright. The sharp-image difference at the defaults is a strength choice, not a weakness. [claude_test_matched.json](claude_test_matched.json)

## Aliasing

HQ deliberately reduces gain where the slope evidence says the content is not blurred. That protects clean content and is where its blur, upscale and noise lead comes from. Aliased input looks like that clean content to the estimator, so HQ sharpens it less: alias LPIPS is 0.1857 for HQ and 0.1745 for Lite. On validation, raising HQ's low-confidence gain from 0.297 to 0.5 improved alias only from 0.1786 to 0.1761, and it worsened the composite from 0.7156 to 0.7246 through sharp-image changes. That trade was rejected. For heavily aliased games, Lite is the better tier: it beats every competitor on alias at both its default and matched strengths.
