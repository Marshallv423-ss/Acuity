#!/bin/sh
# Wait until Dawnwalker exits, then run P8 timing and the noise-floor cost ablation (uncontended GPU).
cd /e/sharpening/bench
while tasklist //FI "IMAGENAME eq Dawnwalker.exe" 2>/dev/null | grep -qi dawnwalker; do sleep 30; done
sleep 20
python _time_modes8.py > research/_time8.log 2>&1
python _cost.py > research/_cost.log 2>&1
echo TIMINGDONE >> research/_time8.log
