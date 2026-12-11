#!/bin/sh
# P22: peak support on P21's ceiling (pspm), then D7 (dr7pm), 8 dev sets vs production
cd "$(dirname "$0")"
for v in pspm dr7pm; do
  python _p20_sets.py research/claude_p22_sets_$v.json ../Acuity.fx ext/p21work/AcuityP21v_$v.fx gameir_train qrisp_train qrisp_train2 fh6_dev srgd_test dev splat_dev bsds_val
done
