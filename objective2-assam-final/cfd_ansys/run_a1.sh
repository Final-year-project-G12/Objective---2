#!/bin/bash
cd "$(dirname "$0")"
PY=/c/Python314/python
export PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1 CFD_T_WATER_K=328.15 CFD_MUSHY_K=5
for try in 1 2 3; do
  $PY import_mesh.py new_cases/a1_capsule.cgns a1_capsule > runs/a1_import.log 2>&1
  [ -f /c/fluent_work/a1_capsule_mesh_only.cas.h5 ] && break
  sleep 45
done
sleep 30
$PY pyfluent_capsule_melt.py /c/fluent_work/a1_capsule_mesh_only.cas.h5 cases/pcm_savE_OM46.json 3_s_1 3_s_2 2_l_11 2_l_10 2_l_8 2_l_9 2_l_7 2_l_5 2.43e-4 2.0 1800 runs/a1_OM46 > runs/a1_OM46.log 2>&1
echo "regime 1 rerun done $(date)" >> runs/driver_new.log
