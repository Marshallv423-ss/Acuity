#!/bin/sh
# P22: c4mk dev-time criterion 5 (thin probe, temporal still / moving) before its fresh held-out run
cd "$(dirname "$0")"
python _p21_thin.py research/claude_p22_thin_c4mk.json P22a=../Acuity.fx c4mk=ext/p21work/AcuityP21v_c4mk.fx
for k in still moving; do
  P21_NOBASE=1 P21_VARIANTS="P22a=../Acuity.fx,c4mk=ext/p21work/AcuityP21v_c4mk.fx" python _p21_temporal.py research/claude_p22_temporal_${k}_c4mk.json $k
done
