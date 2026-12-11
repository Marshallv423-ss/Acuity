#!/bin/sh
# P22 T12: still segments at 4 frame rates, production vs fpsn (P21_NOBASE)
cd "$(dirname "$0")"
for ms in 4.17 8.33 16.7 33.3; do
  P21_MS=$ms P21_NOBASE=1 P21_VARIANTS="P22a=../Acuity.fx,fpsn=ext/p21work/AcuityP21v_fpsn.fx" python _p21_temporal.py research/claude_p22_temporal_still_fpsn_ms$ms.json still
done
