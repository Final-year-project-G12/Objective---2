#!/bin/bash
# Assam L8, Tamil Nadu reference (objective2-tamilnadu/ansys run_v7_pcm_comparison.sh and run_v8_flow_sweep.sh), same settings:
# one capsule mesh (Assam new optimum, median inner R 30.67 mm, outer 31.47 mm), capsule solid at 30 C, water 70 C, mushy band 10 K,
# Coupled p-v + first-order upwind, buoyancy off (2-D half-slice), dt 20 s x 1080 = 6 h; inlet velocity = TN unit-cell scaling
# 1.4386e-3 m/s per kg/s (0.010 / 0.030 / 0.050 kg/s -> 1.4386e-5 / 4.3159e-5 / 7.1932e-5 m/s).
# v7: every Assam O1 PCM at 0.030 kg/s;  v8: flow sweep with the chosen PCM (n-Tricosane); its 0.030 point is the v7 run.
# PCM properties: cfd_ansys/cases/l8_*.json (node-model values from pcm_database_assam.csv). Sequential (one Student licence).
# Consistency cross-check only, never validation (plan R17/R19).
cd "$(dirname "$0")"
PY=/c/Python314/python
export PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1 V4_SCHEME=Coupled V4_ORDER=first CFD_T_WATER_K=343.15 CFD_MUSHY_K=10
MESH="C:/fluent_work/l8_capsule_mesh_only.cas.h5"
ZONES="3_s_1 3_s_2 2_l_7 2_l_9 2_l_8 2_l_11 2_l_10 2_l_5"
mkdir -p runs
run () {  # run <tag> <pcm card> <velocity>
  echo "=== $1 start $(date)" >> runs/driver.log
  $PY pyfluent_v4_melt_assam.py "$MESH" "../cfd_ansys/cases/$2.json" $ZONES "$3" 20.0 1080 "runs/$1" > "runs/$1.log" 2>&1
  echo "=== $1 done $(date) exit=$?" >> runs/driver.log
  sleep 20
}
run v7_n_Tricosane l8_n_Tricosane 4.3159e-05
run v7_savE_OM46   l8_savE_OM46   4.3159e-05
run v7_savE_OM49   l8_savE_OM49   4.3159e-05
run v8_flow_0p010  l8_n_Tricosane 1.4386e-05
run v8_flow_0p050  l8_n_Tricosane 7.1932e-05
echo V7V8_DONE >> runs/driver.log
