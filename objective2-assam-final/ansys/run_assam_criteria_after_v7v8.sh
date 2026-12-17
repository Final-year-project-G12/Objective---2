#!/bin/bash
# Queued behind run_assam_v7_v8.sh (one Fluent Student licence): Tamil Nadu criteria study re-run around the Assam optimum,
# then the Tamil Nadu post-processing (GIF videos, comparison plot, READMEs, HOW_THEY_CHANGE.md, portal, plotly page).
cd "$(dirname "$0")"
until grep -q V7V8_DONE runs/driver.log 2>/dev/null; do sleep 30; done
export PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1 PYTHONPATH="$(cd .. && pwd)"
PY=/c/Python314/python
$PY criteria_common/run_all_fluent.py --hours 2 > runs/criteria_fluent.log 2>&1
for s in build_gifs make_readmes make_how_they_change plot_comparison build_portal build_plotly; do
  $PY criteria_common/$s.py > runs/post_$s.log 2>&1; echo "$s exit $?" >> runs/criteria_driver.log
done
echo CRITERIA_DONE >> runs/criteria_driver.log
