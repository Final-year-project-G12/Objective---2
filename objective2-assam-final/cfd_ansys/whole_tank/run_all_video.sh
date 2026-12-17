#!/bin/bash
# frames every 2 simulated minutes (60 per regime) for the mp4 videos; tag "vid" keeps the earlier 10-minute runs untouched
cd "$(dirname "$0")/../.."
for r in 0 1 2; do
  /c/Python314/python cfd_ansys/whole_tank/run_whole_tank.py $r --hours 2 --dt 60 --nx 360 --ny 640 --tag vid --frame-every 2 --print-every 20 > cfd_ansys/whole_tank/log_a${r}_vid.txt 2>&1
done
echo ALL_DONE > cfd_ansys/whole_tank/all_done_vid.txt
