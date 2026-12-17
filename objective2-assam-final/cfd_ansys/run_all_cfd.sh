#!/bin/bash
# Sequential (single Student licence) CFD for the 3 selected Assam designs. dt 2 s x 1800 steps = 1 h of charging.
cd "$(dirname "$0")"
export PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1 CFD_T_WATER_K=328.15 CFD_MUSHY_K=5
for r in 0 2 1; do
  python pyfluent_capsule_melt.py /c/fluent_work/r${r}_capsule_mesh_only.cas.h5 cases/pcm_savE_OM46.json 3_s_1 3_s_2 2_l_11 2_l_10 2_l_8 2_l_9 2_l_7 2_l_5 3.3e-4 2.0 1800 runs/r${r}_OM46 > runs/r${r}_OM46.log 2>&1
  echo "regime $r done $(date)" >> runs/driver.log
done
