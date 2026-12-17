#!/bin/bash
for d in $HOME/as_runs/*_n40*; do
  n=$(basename $d)
  t=$(grep -E "^Time = " $d/log.buoyantPimpleFoam 2>/dev/null | tail -1)
  f=$(tail -n 1 $d/postProcessing/meltAndTemp/0/volFieldValue.dat 2>/dev/null)
  echo "$n | $t | $f"
done
