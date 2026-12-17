#!/bin/bash
cd "$(dirname "$0")"
until grep -q CRITERIA_DONE runs/criteria_driver.log 2>/dev/null; do sleep 20; done
export PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1 PYTHONPATH="$(cd .. && pwd)"
PY=/c/Python314/python
for c in criteria_3_80_capsules criteria_5_10pct_of_optimal; do
  $PY criteria_common/run_all_fluent.py --hours 2 --only $c >> runs/criteria_fluent_retry.log 2>&1
done
for s in build_gifs make_readmes make_how_they_change plot_comparison build_portal build_plotly; do
  $PY criteria_common/$s.py > runs/post2_$s.log 2>&1; echo "$s exit $?" >> runs/criteria_driver2.log
done
echo CRITERIA2_DONE >> runs/criteria_driver2.log
