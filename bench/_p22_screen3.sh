#!/bin/sh
# P22: c4mk (c4m22 + Strength x0.975) and dr7ps (D7 + ps100np on P21's ceiling), 8 dev sets vs production
cd "$(dirname "$0")"
for v in c4mk dr7ps; do
  python _p20_sets.py research/claude_p22_sets_$v.json ../Acuity.fx ext/p21work/AcuityP21v_$v.fx gameir_train qrisp_train qrisp_train2 fh6_dev srgd_test dev splat_dev bsds_val
done
