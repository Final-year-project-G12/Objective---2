#!/bin/bash
# Assam common-plant optimum (L8 cross-check). 2-D half-slice capsule melt, buoyancy off, dt 2 s x 1800 steps = 1 h of charging.
# Capsule outer radius = chosen R_in + 0.8 mm wall. Inlet velocity = 0.030 kg/s / (988 kg/m3 * tank cross-section 0.125 m2) = 2.43e-4 m/s.
# Water 55 C (328.15 K). Sequential: one Student licence (waits between Fluent sessions). Consistency cross-check only, never validation.
cd "$(dirname "$0")"
PY=/c/Python314/python
export PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1 CFD_T_WATER_K=328.15 CFD_MUSHY_K=5
for r in 0 1 2; do
  [ -f /c/fluent_work/a${r}_capsule_mesh_only.cas.h5 ] || { $PY import_mesh.py new_cases/a${r}_capsule.cgns a${r}_capsule > runs/a${r}_import.log 2>&1; sleep 30; }
done
for r in 0 1 2; do
  $PY pyfluent_capsule_melt.py /c/fluent_work/a${r}_capsule_mesh_only.cas.h5 cases/pcm_savE_OM46.json 3_s_1 3_s_2 2_l_11 2_l_10 2_l_8 2_l_9 2_l_7 2_l_5 2.43e-4 2.0 1800 runs/a${r}_OM46 > runs/a${r}_OM46.log 2>&1
  echo "regime $r done $(date)" >> runs/driver_new.log
  sleep 30
done
