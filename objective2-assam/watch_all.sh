#!/bin/bash
# emits one line per NEW event: training checkpoint/done/error, CFD progress/finish; plus a heartbeat every 10 min
cd "$(dirname "$0")"
declare -A seen
beat=0
for f in results/o3/train_dqn_r*_s*.log results/o3/train_sac_r*_s*.log; do [ -f "$f" ] && seen[$f]=$(wc -l < "$f"); done
while true; do
  for f in results/o3/train_dqn_r*_s*.log results/o3/train_sac_r*_s*.log; do
    [ -f "$f" ] || continue
    n=$(wc -l < "$f"); k="$f"
    if [ "${seen[$k]:-0}" != "$n" ]; then
      seen[$k]=$n; echo "$(basename $f .log): $(tail -n1 $f | cut -c1-110)"
    fi
    if grep -q Traceback "$f" && [ -z "${seen[err$f]}" ]; then seen[err$f]=1; echo "ERROR in $f"; fi
  done
  for f in cfd_ansys/runs/r2_OM46.log cfd_ansys/runs/r0_OM46_v10x.log; do
    [ -f "$f" ] || continue
    if grep -q "Clean exit" "$f" && [ -z "${seen[fin$f]}" ]; then seen[fin$f]=1; echo "CFD FINISHED: $f"; fi
    if grep -q -E "ABORT|LaunchFluentError|floating point" "$f" && [ -z "${seen[cerr$f]}" ]; then seen[cerr$f]=1; echo "CFD PROBLEM: $f"; fi
  done
  if [ -f results/o3/eval_sac.log ] && grep -q -E "Traceback|test" results/o3/eval_sac.log && [ -z "${seen[evalsac]}" ] && ! pgrep -f evaluate_dqn_sac >/dev/null 2>&1; then :; fi
  beat=$((beat+1))
  if [ $((beat % 40)) -eq 0 ]; then
    echo "HEARTBEAT $(date +%H:%M) cfd_r2:$(grep -c 'Flow time' cfd_ansys/runs/r2_OM46.log 2>/dev/null)/1800 python_procs:$(tasklist | grep -c python)"
  fi
  sleep 15
done
