#!/bin/bash
for d in $HOME/as_runs/*_n40*; do sed -i -E "s/endTime ([0-9.e+]+);/endTime 4200;/" $d/system/controlDict; echo "capped $(basename $d): $(grep -o 'endTime [0-9.]*;' $d/system/controlDict)"; done
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
for d in "$ROOT"/cfd_openfoam/cases_l8/*_n40*; do
  [ -d $d ] || continue
  if [ ! -d $HOME/as_runs/$(basename $d) ]; then sed -i -E "s/endTime ([0-9.e+]+);/endTime 3600;/" $d/system/controlDict; echo "pending $(basename $d): $(grep -o 'endTime [0-9.]*;' $d/system/controlDict)"; fi
done
