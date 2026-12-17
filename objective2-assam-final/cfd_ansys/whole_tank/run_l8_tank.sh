#!/bin/bash
# L8 whole-tank 2-D proxy discharge (plan section 6): 60 min, capsules start melted at 70 C, water 30 C, no sun, adiabatic.
# (a) the seven criteria around the regime-1 optimum (specs/crit0..6.json); (b) the optimal design of regimes 0, 2, 3.
# Drawn capsules = round(N x 34/104), drawn radius = 0.5 R_in (Tamil Nadu proxy rule). kWh come from the node model (results/l8_criteria_r1.csv).
# Sequential (one Student licence); waits for the melting study to finish. Consistency cross-check only, never validation.
cd "$(dirname "$0")/../.."
until grep -q L8_MELT_DONE cfd_ansys/runs/l8_driver.log 2>/dev/null; do sleep 30; done
export PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1
for k in 0 1 2 3 4 5 6; do
  /c/Python314/python cfd_ansys/whole_tank/run_whole_tank.py 1 --hours 1 --dt 60 --nx 360 --ny 640 --tag l8crit$k --spec cfd_ansys/whole_tank/specs/crit$k.json > cfd_ansys/whole_tank/log_l8crit$k.txt 2>&1
  echo "crit $k done $(date)" >> cfd_ansys/whole_tank/l8_driver.log; sleep 20
done
for r in 0 2 3; do
  /c/Python314/python cfd_ansys/whole_tank/run_whole_tank.py $r --hours 1 --dt 60 --nx 360 --ny 640 --tag l8opt > cfd_ansys/whole_tank/log_l8opt_r$r.txt 2>&1
  echo "opt r$r done $(date)" >> cfd_ansys/whole_tank/l8_driver.log; sleep 20
done
echo L8_TANK_DONE >> cfd_ansys/whole_tank/l8_driver.log
