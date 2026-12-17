#!/bin/bash
# O2 after the release (plan: M1 after L9; supplementary studies after the main result, never for selection; R20 manifest).
cd "$(dirname "$0")"
export PYTHONIOENCODING=utf-8
for st in m1 figures supplementary manifest; do
  echo "=== $(date +%H:%M:%S) stage $st" >> results/logs/o2_post.log
  /c/Python314/python pipeline.py --state assam --stage $st --jobs 3 --matlab "C:/MATLAB/R2024a/bin/matlab.exe" > results/logs/stage_$st.log 2>&1 && echo "=== $(date +%H:%M:%S) done $st" >> results/logs/o2_post.log || echo "FAILED $st" >> results/logs/o2_post.log
done
echo O2_POST_DONE >> results/logs/o2_post.log
