#!/bin/bash
# waits for the regime-2 run (single Student licence), then runs regime 0 at 10x inlet velocity (interstitial-velocity sensitivity)
cd "$(dirname "$0")"
until grep -q "Clean exit" runs/r2_OM46.log 2>/dev/null; do sleep 15; done
sleep 20
export PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1 CFD_T_WATER_K=328.15 CFD_MUSHY_K=5
python pyfluent_capsule_melt.py /c/fluent_work/r0_capsule_mesh_only.cas.h5 cases/pcm_savE_OM46.json 3_s_1 3_s_2 2_l_11 2_l_10 2_l_8 2_l_9 2_l_7 2_l_5 3.3e-3 2.0 1800 runs/r0_OM46_v10x > runs/r0_OM46_v10x.log 2>&1
echo done >> runs/sens_done.log
