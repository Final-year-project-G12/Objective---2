# 6. 50 % of the optimal PCM

**Rule:** 50 % of the optimal capsule count at the optimal radius and arrangement.

## Parameters

| parameter | this criteria | optimal |
|---|---|---|
| capsule inner radius | 29.9 mm | 40.0 mm |
| capsules (real, 3-D) | 165 (50 % of optimal) | 104 |
| PCM volume fraction | 20.0 % | 29.6 % |
| flow | 0.0300 kg/s | 0.0388 kg/s |
| arrangement | single-layer | staggered |
| PCM | n-Tricosane (C23) (Regime 1) | n-Tricosane (C23) |
| **drawn in Fluent (2-D proxy)** | **54 capsules, inner R 15.0 mm** | 34, 20 mm |

## Result of the optimiser's own simulator (select years 2020-21, vs plain water tank)

| metric | this criteria | optimal | difference |
|---|---|---|---|
| PCM mass | 14.7 kg | 29.5 kg | -14.7 |
| **g_window** (extra evening heat) | **68.0 kWh/yr** | 118.6 | -50.5  (57 % of optimal) |
| g_annual | 72.7 kWh/yr | 127.7 | -55.0 |
| d_overheat (lower better) | 777 h/yr | 648 | +128 |
| peak PCM T | 62.20 C (limit 65) | | PASS |
| peak water T | 72.12 C (limit 75) | | PASS |

## How the final design is selected - and where this one stops

* Rule A (gain > 31.8 kWh noise band): **pass**
* S0 (within the band of the best g_window 121.1): **OUT**
* S1 (low overheating, only for S0 members): **n/a**
* **Verdict:** works and beats plain water, but eliminated at S0 (too far below the best g_window)

**Why it is not optimal:** Half the PCM: see the node-model verdict.

## Files

| file | what |
|---|---|
| `criteria.json` | design, 2-D proxy, run settings |
| `fluent_tank_discharge_criteria.py` | copy of `../fluent_tank_discharge.py` driven by this criteria (builds its own mesh, runs Fluent, prints the time table, saves pictures) |
| `make_system_mesh.py` | mesh builder with an exact `n_capsules` argument |
| `run_node_model.py`, `scenarios.py` | the objective-value side (gates, funnel verdict, one-day time behaviour) |
| `node_model_terminal.txt`, `node_model_results.json`, `node_model_day.csv/.png` | its output |
| `fluent_terminal.log`, `*_discharge_timeseries.csv`, `figures/*.png` | Fluent output (after `python fluent_tank_discharge_criteria.py`) |

## Fluent whole-tank discharge (this run)

water 30.00 -> 34.27 C; capsules 70.00 -> 47.34 C; liquid fraction 1.00 -> 0.49; heat given to the water 4869 kJ per metre of depth.

![criteria_6_50pct_of_optimal_liqfrac_END.png](figures/criteria_6_50pct_of_optimal_liqfrac_END.png)
![criteria_6_50pct_of_optimal_liqfrac_MID.png](figures/criteria_6_50pct_of_optimal_liqfrac_MID.png)
![criteria_6_50pct_of_optimal_liqfrac_START.png](figures/criteria_6_50pct_of_optimal_liqfrac_START.png)
![criteria_6_50pct_of_optimal_temp_END.png](figures/criteria_6_50pct_of_optimal_temp_END.png)
![criteria_6_50pct_of_optimal_temp_MID.png](figures/criteria_6_50pct_of_optimal_temp_MID.png)
![criteria_6_50pct_of_optimal_temp_START.png](figures/criteria_6_50pct_of_optimal_temp_START.png)