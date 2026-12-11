#!/bin/sh
# P22: c4mk single fresh held-out run (criteria 1-3), then visibility (criterion 4); every accepted tile
cd "$(dirname "$0")"
P20_TILES=200 python _p20_sets.py research/claude_p22_fresh_c4mk.json ../Acuity.fx ext/p21work/AcuityP21v_c4mk.fx qrisp_fresh gameir_fresh fh6_test
P20_TILES=200 python _p22_oorvis.py research/claude_p22_fresh_oorvis_c4mk.json ../Acuity.fx ext/p21work/AcuityP21v_c4mk.fx 1.6 qrisp_fresh gameir_fresh fh6_test
