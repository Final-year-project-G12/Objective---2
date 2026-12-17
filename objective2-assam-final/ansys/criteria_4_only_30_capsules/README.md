# 4. only 30 capsules

**Rule:** 30 capsules at the optimal radius and arrangement.

## Parameters

| parameter | this criteria | optimal |
|---|---|---|
| capsule inner radius | 29.9 mm | 40.0 mm |
| capsules (real, 3-D) | 30 (9 % of optimal) | 104 |
| PCM volume fraction | 3.6 % | 29.6 % |
| flow | 0.0300 kg/s | 0.0388 kg/s |
| arrangement | single-layer | staggered |
| PCM | n-Tricosane (C23) (Regime 1) | n-Tricosane (C23) |
| **drawn in Fluent (2-D proxy)** | **10 capsules, inner R 15.0 mm** | 34, 20 mm |

## Result of the optimiser's own simulator (select years 2020-21, vs plain water tank)

| metric | this criteria | optimal | difference |
|---|---|---|---|
| PCM mass | 2.7 kg | 29.5 kg | -26.8 |
| **g_window** (extra evening heat) | **15.3 kWh/yr** | 118.6 | -103.2  (13 % of optimal) |
| g_annual | 16.2 kWh/yr | 127.7 | -111.5 |
| d_overheat (lower better) | 856 h/yr | 648 | +207 |
| peak PCM T | 62.30 C (limit 65) | | PASS |
| peak water T | 72.13 C (limit 75) | | PASS |

## How the final design is selected - and where this one stops

* Rule A (gain > 31.8 kWh noise band): **FAIL**
* S0 (within the band of the best g_window 121.1): **OUT**
* S1 (low overheating, only for S0 members): **n/a**
* **Verdict:** eliminated at Rule A (gain inside the noise band = no better than a plain tank)

**Why it is not optimal:** About a tenth of the optimal PCM mass: see the node-model verdict.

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

water 30.00 -> 31.11 C; capsules 70.00 -> 43.08 C; liquid fraction 1.00 -> 0.15; heat given to the water 1427 kJ per metre of depth.

![criteria_4_only_30_capsules_liqfrac_END.png](figures/criteria_4_only_30_capsules_liqfrac_END.png)
![criteria_4_only_30_capsules_liqfrac_MID.png](figures/criteria_4_only_30_capsules_liqfrac_MID.png)
![criteria_4_only_30_capsules_liqfrac_START.png](figures/criteria_4_only_30_capsules_liqfrac_START.png)
![criteria_4_only_30_capsules_temp_END.png](figures/criteria_4_only_30_capsules_temp_END.png)
![criteria_4_only_30_capsules_temp_MID.png](figures/criteria_4_only_30_capsules_temp_MID.png)
![criteria_4_only_30_capsules_temp_START.png](figures/criteria_4_only_30_capsules_temp_START.png)