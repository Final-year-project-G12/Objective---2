#!/bin/bash
# L8 melting study around the NEW Assam optimum (plan section 6): one capsule (median optimum, inner R 30.67 mm, outer 31.47 mm), solid at 30 C,
# 70 C water at the design through-velocity 2.43e-4 m/s, 2 h, every O1 PCM, ONE mesh, 2-D half-slice, buoyancy off, Coupled p-v, first-order
# upwind (the Tamil Nadu fix), mushy band 2 K (node-model Tm +- 1 K). dt 4 s; if a run diverges (T_mean > 400 K) it is repeated at dt 2 s.
# Sequential: one Student licence. Consistency cross-check only, never validation (R17).
cd "$(dirname "$0")"
PY=/c/Python314/python
export PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1 CFD_T_WATER_K=343.15 CFD_MUSHY_K=2 V4_SCHEME=Coupled V4_ORDER=first
Z="3_s_1 3_s_2 2_l_7 2_l_9 2_l_8 2_l_11 2_l_10 2_l_5"
for p in n_Tricosane savE_OM46 savE_OM49; do
  $PY pyfluent_capsule_melt.py /c/fluent_work/l8_capsule_mesh_only.cas.h5 cases/l8_$p.json $Z 2.43e-4 4.0 1800 runs/l8_$p > runs/l8_$p.log 2>&1
  bad=$($PY -c "import pandas as pd;d=pd.read_csv('runs/l8_${p}_melt_history.csv');print(int((d.T_capsule_mean_K>400).any()))" 2>/dev/null || echo 1)
  if [ "$bad" = "1" ]; then
    echo "$p diverged at dt 4 s -> dt 2 s" >> runs/l8_driver.log
    $PY pyfluent_capsule_melt.py /c/fluent_work/l8_capsule_mesh_only.cas.h5 cases/l8_$p.json $Z 2.43e-4 2.0 3600 runs/l8_$p > runs/l8_$p.log 2>&1
  fi
  echo "$p done $(date)" >> runs/l8_driver.log
  sleep 20
done
echo L8_MELT_DONE >> runs/l8_driver.log
