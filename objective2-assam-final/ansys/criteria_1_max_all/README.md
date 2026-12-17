# 1. MAX of every parameter

**Rule:** Radius and PCM fraction at their upper bounds (40 mm, 40 %), densest packing; flow fixed (R6).

## Parameters

| parameter | this criteria | optimal |
|---|---|---|
| capsule inner radius | 40.0 mm | 40.0 mm |
| capsules (real, 3-D) | 140 (42 % of optimal) | 104 |
| PCM volume fraction | 39.8 % | 29.6 % |
| flow | 0.0300 kg/s | 0.0388 kg/s |
| arrangement | staggered | staggered |
| PCM | n-Tricosane (C23) (Regime 1) | n-Tricosane (C23) |
| **drawn in Fluent (2-D proxy)** | **46 capsules, inner R 20.0 mm** | 34, 20 mm |

## Result of the optimiser's own simulator (select years 2020-21, vs plain water tank)

| metric | this criteria | optimal | difference |
|---|---|---|---|
| PCM mass | 29.9 kg | 29.5 kg | +0.5 |
| **g_window** (extra evening heat) | **109.7 kWh/yr** | 118.6 | -8.8  (93 % of optimal) |
| g_annual | 119.9 kWh/yr | 127.7 | -7.8 |
| d_overheat (lower better) | 620 h/yr | 648 | -28 |
| peak PCM T | 62.30 C (limit 65) | | PASS |
| peak water T | 72.25 C (limit 75) | | PASS |

## How the final design is selected - and where this one stops

* Rule A (gain > 31.8 kWh noise band): **pass**
* S0 (within the band of the best g_window 121.1): **in**
* S1 (low overheating, only for S0 members): **in**
* **Verdict:** statistically TIED with the optimum (gain difference -8.8 kWh is inside the 31.8 kWh band); loses the final tie-break: PCM mass 29.91 vs 29.45 kg, 140 vs 330 capsules

**Why it is not optimal:** See the node-model verdict (gain against the band, PCM mass, overheating).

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

water 30.00 -> 36.62 C; capsules 70.00 -> 47.95 C; liquid fraction 1.00 -> 0.55; heat given to the water 6979 kJ per metre of depth.

![criteria_1_max_all_liqfrac_END.png](figures/criteria_1_max_all_liqfrac_END.png)
![criteria_1_max_all_liqfrac_MID.png](figures/criteria_1_max_all_liqfrac_MID.png)
![criteria_1_max_all_liqfrac_START.png](figures/criteria_1_max_all_liqfrac_START.png)
![criteria_1_max_all_temp_END.png](figures/criteria_1_max_all_temp_END.png)
![criteria_1_max_all_temp_MID.png](figures/criteria_1_max_all_temp_MID.png)
![criteria_1_max_all_temp_START.png](figures/criteria_1_max_all_temp_START.png)