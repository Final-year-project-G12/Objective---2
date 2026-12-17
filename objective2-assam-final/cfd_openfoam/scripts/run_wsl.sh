#!/bin/bash
# run one generated case on the WSL Linux filesystem (faster than /mnt), then copy results back.  usage (in WSL): scripts/run_wsl.sh /mnt/m/.../cases/<case>
SRC="$(readlink -f "$1")"; NAME="$(basename "$SRC")"; RUN=$HOME/as_runs/$NAME
source /usr/lib/openfoam/openfoam2312/etc/bashrc
mkdir -p $HOME/as_runs; rm -rf "$RUN"; cp -r "$SRC" "$RUN"; cd "$RUN"
START=$(date +%s)
./Allrun
echo "wall_seconds $(( $(date +%s) - START ))" > wall_time.txt
cp -r "$RUN"/. "$SRC"/
