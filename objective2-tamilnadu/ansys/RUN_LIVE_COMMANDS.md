# Run the criteria LIVE in ANSYS Fluent (your terminal)

Rules: **close any other Fluent window first** (Student licence = 1 session). Run ONE case at a time.
If launch says "Unexpected license problem": `Get-Process fluent,ansyscl,cx* | Stop-Process -Force` (PowerShell) and retry.
Each case opens the Fluent window and re-draws the temperature contour every simulated minute, prints the
time table in the terminal, saves START/MID/END pictures + a CSV, then waits for Enter before closing.
Add `--hours 0.5` for a quicker look (default 1 h).

```bash
cd ansys/regime0/criteria_0_optimal_reference     && python fluent_tank_discharge_criteria.py --live
cd ansys/regime0/criteria_1_max_all               && python fluent_tank_discharge_criteria.py --live
cd ansys/regime0/criteria_2_min_all               && python fluent_tank_discharge_criteria.py --live
cd ansys/regime0/criteria_3_ok_not_optimal        && python fluent_tank_discharge_criteria.py --live
cd ansys/regime0/criteria_4_only_30_capsules      && python fluent_tank_discharge_criteria.py --live
cd ansys/regime0/criteria_5_10pct_of_optimal      && python fluent_tank_discharge_criteria.py --live
cd ansys/regime0/criteria_6_50pct_of_optimal      && python fluent_tank_discharge_criteria.py --live
```
(paths relative to `objective2_design_optimization/`; use `cd ..` between cases)

Headless, all seven of regime 0 in a row (no window, 10–15 min each): `python ansys/criteria_common/run_all_fluent.py`
After any runs: `python ansys/criteria_common/plot_comparison.py` and `python ansys/criteria_common/build_plotly.py`
(the interactive page then also shows the Fluent curves), `python ansys/criteria_common/make_readmes.py`.

Regimes 1 and 2 (RT57HC) live in `ansys/regime1/` and `ansys/regime2/` (same seven criteria; each folder runs with the same command).
All fourteen headless, resumable: `python scripts/c26_fluent_regimes.py 1 2`.

Interactive page: open `ansys/criteria_common/CRITERIA_interactive.html` in a browser.
