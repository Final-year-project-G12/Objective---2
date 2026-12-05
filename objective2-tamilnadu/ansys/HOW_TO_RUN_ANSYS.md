# ANSYS Fluent (2026 R1 Student) — how to run

**One session at a time** (Student licence). Close any Fluent window first. "Unexpected license problem" usually means a leftover
process from an earlier session:

```powershell
Get-Process fluent,ansyscl,cx*,fl_mpi* -ErrorAction SilentlyContinue | Stop-Process -Force
```

## Seven what-if designs, all three regimes

| Regime | Folder | Run all seven |
|---|---|---|
| 0 | `regime0/criteria_0..6/` (summary in `criteria_common/`) | `python ansys/criteria_common/run_all_fluent.py` |
| 1, 2 | `regime1/`, `regime2/` | `python scripts/c26_fluent_regimes.py 1 2` (resumable) |

Run those from the Objective 2 root. One design live, with the window: see `RUN_LIVE_COMMANDS.md`.

## Demos (from `ansys/`)

| Script | Shows |
|---|---|
| `fluent_tank_discharge.py --regime 0 --hours 1 --live` | the whole tank discharging |
| `fluent_discharge_demo.py --regime 0 --live` | one capsule discharging |
| `fluent_live_demo.py --regime 0` | one capsule melting (`--hours`, `--dt`, `--headless`, `--rebuild-mesh`) |

The capsule demos reuse meshes staged in `C:\fluent_work` on this machine; without them use `--rebuild-mesh` (melting demo).
Designs are read through `o2_designs.py` from `results/c16_funnel_winners.csv`; the demo prints the source. If it says
`HARD-CODED LEGACY FALLBACK`, stop: that is not the current design.

Fluent here is a 2-D shape and time cross-check, not a validation; every kWh number comes from the tank model.
