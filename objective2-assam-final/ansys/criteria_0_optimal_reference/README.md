# 0. OPTIMAL (reference)

**Rule:** The O2 funnel's chosen design for regime 1 (S0/S1/S2, lowest PCM mass): 40 % PCM fraction at the cap.

## Parameters

| parameter | this criteria | optimal |
|---|---|---|
| capsule inner radius | 29.9 mm | 40.0 mm |
| capsules (real, 3-D) | 330 (100 % of optimal) | 104 |
| PCM volume fraction | 40.0 % | 29.6 % |
| flow | 0.0300 kg/s | 0.0388 kg/s |
| arrangement | single-layer | staggered |
| PCM | n-Tricosane (C23) (Regime 1) | n-Tricosane (C23) |
| **drawn in Fluent (2-D proxy)** | **108 capsules, inner R 15.0 mm** | 34, 20 mm |

## Result of the optimiser's own simulator (select years 2020-21, vs plain water tank)

| metric | this criteria | optimal | difference |
|---|---|---|---|
| PCM mass | 29.5 kg | 29.5 kg | +0.0 |
| **g_window** (extra evening heat) | **118.6 kWh/yr** | 118.6 | +0.0  (100 % of optimal) |
| g_annual | 127.7 kWh/yr | 127.7 | +0.0 |
| d_overheat (lower better) | 648 h/yr | 648 | +0 |
| peak PCM T | 62.27 C (limit 65) | | PASS |
| peak water T | 72.20 C (limit 75) | | PASS |

## How the final design is selected - and where this one stops

* Rule A (gain > 31.8 kWh noise band): **pass**
* S0 (within the band of the best g_window 121.1): **in**
* S1 (low overheating, only for S0 members): **in**
* **Verdict:** OPTIMAL (this is the selected design)

**Why it is not optimal:** It IS the optimum - reference for every other run.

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

water 30.00 -> 39.43 C; capsules 70.00 -> 47.76 C; liquid fraction 1.00 -> 0.53; heat given to the water 9113 kJ per metre of depth.

![criteria_0_optimal_reference_liqfrac_END.png](figures/criteria_0_optimal_reference_liqfrac_END.png)
![criteria_0_optimal_reference_liqfrac_MID.png](figures/criteria_0_optimal_reference_liqfrac_MID.png)
![criteria_0_optimal_reference_liqfrac_START.png](figures/criteria_0_optimal_reference_liqfrac_START.png)
![criteria_0_optimal_reference_temp_END.png](figures/criteria_0_optimal_reference_temp_END.png)
![criteria_0_optimal_reference_temp_MID.png](figures/criteria_0_optimal_reference_temp_MID.png)
![criteria_0_optimal_reference_temp_START.png](figures/criteria_0_optimal_reference_temp_START.png)