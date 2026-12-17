#!/bin/sh
# Assam O2 L4-L7 chain (baseline -> select), stops at the first failing stage. Never runs the one-shot test.
cd "$(dirname "$0")"
export PYTHONIOENCODING=utf-8
for st in baseline screening doe surrogate optimize grid band assess select; do
  echo "=== $(date +%H:%M:%S) stage $st"
  /c/Python314/python pipeline.py --state assam --stage $st --jobs ${JOBS:-4} > results/logs/stage_$st.log 2>&1 || { echo "FAILED $st"; exit 1; }
  echo "=== $(date +%H:%M:%S) done $st"
done
echo CHAIN_COMPLETE
