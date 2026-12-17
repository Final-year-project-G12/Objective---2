#!/bin/bash
cd "$(dirname "$0")/../.."
for r in 0 1 2; do
  /c/Python314/python cfd_ansys/whole_tank/run_whole_tank.py $r --hours 2 --dt 60 --nx 360 --ny 640 > cfd_ansys/whole_tank/log_a$r.txt 2>&1
done
echo ALL_DONE > cfd_ansys/whole_tank/all_done.txt
