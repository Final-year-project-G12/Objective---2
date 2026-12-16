#!/bin/bash
# Waits for the Phase 5 DOE, then runs Phase 6 (surrogate), Phase 7 (search + confirmation), Phase 8 (held-out, robustness, cards).
cd "$(dirname "$0")"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONUNBUFFERED=1
until [ -f results/phase5/design_cases.csv ]; do sleep 20; done
echo "=== PHASE 6 $(date)";  python scripts/phase6_surrogate.py        > results/phase6_run.log 2>&1 || { echo "PHASE 6 FAILED"; exit 1; }
echo "=== PHASE 7 $(date)";  python scripts/phase7_search_confirm.py    > results/phase7_run.log 2>&1 || { echo "PHASE 7 FAILED"; exit 1; }
echo "=== PHASE 8 $(date)";  python scripts/phase8_robustness_cards.py  > results/phase8_run.log 2>&1 || { echo "PHASE 8 FAILED"; exit 1; }
echo "=== ALL DONE $(date)"
