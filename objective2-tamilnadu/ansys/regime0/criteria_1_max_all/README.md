# 1. MAX of every parameter

**Rule:** Every knob at its upper bound: R_in 40 mm, PCM fraction 40 %, flow 0.050 kg/s, staggered packing.

## Parameters

| parameter | this criteria | optimal |
|---|---|---|
| capsule inner radius | 40.0 mm | 40.0 mm |
| capsules (real, 3-D) | 140 (100 % of optimal) | 140 |
| PCM volume fraction | 39.8 % | 39.8 % |
| flow | 0.0500 kg/s | 0.0300 kg/s |
| arrangement | staggered | staggered |
| PCM | PureTemp 58 (Regime 0) | PureTemp 58 |
| **drawn in Fluent (2-D proxy)** | **34 capsules, inner R 20.0 mm** | 34, 20 mm |

## Result of the optimiser's own simulator (select years 2020-21, vs plain water tank)

| metric | this criteria | optimal | difference |
|---|---|---|---|
| PCM mass | 33.4 kg | 33.4 kg | +0.0 |
| **g_window** (extra evening heat) | **133.8 kWh/yr** | 129.3 | +4.5  (104 % of optimal) |
| g_annual | 142.7 kWh/yr | 135.8 | +6.9 |
| d_overheat (lower better) | 909 h/yr | 869 | +40 |
| peak PCM T | 62.35 C (limit 65) | | PASS |
| peak water T | 72.10 C (limit 75) | | PASS |

## How the final design is selected - and where this one stops

* Rule A (gain > 30.4 kWh noise band): **pass**
* S0 (within the band of the best g_window 129.7): **in**
* S1 (low overheating, only for S0 members): **out**
* **Verdict:** tied on g_window, eliminated at S1 (more overheating)

**Why it is not optimal:** See node_model_results.json: compare its gain, overheat hours and PCM mass with the optimum; a difference inside the repeatability band is a tie broken by the funnel's S2 rule.

## Files

| file | what |
|---|---|
| `criteria.json` | design, 2-D proxy, run settings |
| `fluent_tank_discharge_criteria.py` | copy of `../../fluent_tank_discharge.py` driven by this criteria (builds its own mesh, runs Fluent, prints the time table, saves pictures) |
| `make_system_mesh.py` | mesh builder with an exact `n_capsules` argument |
| `run_node_model.py`, `scenarios.py` | the objective-value side (gates, funnel verdict, one-day time behaviour) |
| `node_model_terminal.txt`, `node_model_results.json`, `node_model_day.csv/.png` | its output |
| `fluent_terminal.log`, `*_discharge_timeseries.csv`, `figures/*.png` | Fluent output (after `python fluent_tank_discharge_criteria.py`) |

## Fluent whole-tank discharge (this run)

water 30.00 -> 35.48 C; capsules 70.00 -> 56.17 C; liquid fraction 1.00 -> 0.38; heat given to the water 6135 kJ per metre of depth.

![criteria_1_max_all_liqfrac_END.png](figures/criteria_1_max_all_liqfrac_END.png)
![criteria_1_max_all_liqfrac_MID.png](figures/criteria_1_max_all_liqfrac_MID.png)
![criteria_1_max_all_liqfrac_START.png](figures/criteria_1_max_all_liqfrac_START.png)
![criteria_1_max_all_temp_END.png](figures/criteria_1_max_all_temp_END.png)
![criteria_1_max_all_temp_MID.png](figures/criteria_1_max_all_temp_MID.png)
![criteria_1_max_all_temp_START.png](figures/criteria_1_max_all_temp_START.png)