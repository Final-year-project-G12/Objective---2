# 5. 10 % of the optimal PCM

**Rule:** 10 % of the optimal capsule count at the optimal radius and arrangement.

## Parameters

| parameter | this criteria | optimal |
|---|---|---|
| capsule inner radius | 29.9 mm | 40.0 mm |
| capsules (real, 3-D) | 33 (10 % of optimal) | 104 |
| PCM volume fraction | 4.0 % | 29.6 % |
| flow | 0.0300 kg/s | 0.0388 kg/s |
| arrangement | single-layer | staggered |
| PCM | n-Tricosane (C23) (Regime 1) | n-Tricosane (C23) |
| **drawn in Fluent (2-D proxy)** | **11 capsules, inner R 15.0 mm** | 34, 20 mm |

## Result of the optimiser's own simulator (select years 2020-21, vs plain water tank)

| metric | this criteria | optimal | difference |
|---|---|---|---|
| PCM mass | 2.9 kg | 29.5 kg | -26.5 |
| **g_window** (extra evening heat) | **14.8 kWh/yr** | 118.6 | -103.7  (13 % of optimal) |
| g_annual | 15.8 kWh/yr | 127.7 | -112.0 |
| d_overheat (lower better) | 917 h/yr | 648 | +268 |
| peak PCM T | 62.26 C (limit 65) | | PASS |
| peak water T | 72.13 C (limit 75) | | PASS |

## How the final design is selected - and where this one stops

* Rule A (gain > 31.8 kWh noise band): **FAIL**
* S0 (within the band of the best g_window 121.1): **OUT**
* S1 (low overheating, only for S0 members): **n/a**
* **Verdict:** eliminated at Rule A (gain inside the noise band = no better than a plain tank)

**Why it is not optimal:** Almost negligible latent store: see the node-model verdict.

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

water 30.00 -> 31.17 C; capsules 70.00 -> 43.60 C; liquid fraction 1.00 -> 0.18; heat given to the water 1501 kJ per metre of depth.

![criteria_5_10pct_of_optimal_liqfrac_END.png](figures/criteria_5_10pct_of_optimal_liqfrac_END.png)
![criteria_5_10pct_of_optimal_liqfrac_MID.png](figures/criteria_5_10pct_of_optimal_liqfrac_MID.png)
![criteria_5_10pct_of_optimal_liqfrac_START.png](figures/criteria_5_10pct_of_optimal_liqfrac_START.png)
![criteria_5_10pct_of_optimal_temp_END.png](figures/criteria_5_10pct_of_optimal_temp_END.png)
![criteria_5_10pct_of_optimal_temp_MID.png](figures/criteria_5_10pct_of_optimal_temp_MID.png)
![criteria_5_10pct_of_optimal_temp_START.png](figures/criteria_5_10pct_of_optimal_temp_START.png)