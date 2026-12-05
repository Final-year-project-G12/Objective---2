# 3. NOT optimal, but working

**Rule:** a real evaluated candidate of the funnel pool (N = 132).

## Parameters

| parameter | this criteria | optimal |
|---|---|---|
| capsule inner radius | 40.0 mm | 40.0 mm |
| capsules (real, 3-D) | 132 (94 % of optimal) | 140 |
| PCM volume fraction | 37.5 % | 39.8 % |
| flow | 0.0300 kg/s | 0.0300 kg/s |
| arrangement | staggered | staggered |
| PCM | PureTemp 58 (Regime 0) | PureTemp 58 |
| **drawn in Fluent (2-D proxy)** | **32 capsules, inner R 20.0 mm** | 34, 20 mm |

## Result of the optimiser's own simulator (select years 2020-21, vs plain water tank)

| metric | this criteria | optimal | difference |
|---|---|---|---|
| PCM mass | 31.5 kg | 33.4 kg | -1.9 |
| **g_window** (extra evening heat) | **127.3 kWh/yr** | 129.3 | -2.0  (98 % of optimal) |
| g_annual | 133.7 kWh/yr | 135.8 | -2.1 |
| d_overheat (lower better) | 943 h/yr | 869 | +74 |
| peak PCM T | 62.30 C (limit 65) | | PASS |
| peak water T | 72.05 C (limit 75) | | PASS |

## How the final design is selected - and where this one stops

* Rule A (gain > 30.4 kWh noise band): **pass**
* S0 (within the band of the best g_window 129.7): **in**
* S1 (low overheating, only for S0 members): **out**
* **Verdict:** tied on g_window, eliminated at S1 (more overheating)

**Why it is not optimal:** Passes the hard gates and beats the plain tank but delivers less than the optimum: see node_model_results.json.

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

water 30.00 -> 35.14 C; capsules 70.00 -> 56.08 C; liquid fraction 1.00 -> 0.37; heat given to the water 5824 kJ per metre of depth.

![criteria_3_ok_not_optimal_liqfrac_END.png](figures/criteria_3_ok_not_optimal_liqfrac_END.png)
![criteria_3_ok_not_optimal_liqfrac_MID.png](figures/criteria_3_ok_not_optimal_liqfrac_MID.png)
![criteria_3_ok_not_optimal_liqfrac_START.png](figures/criteria_3_ok_not_optimal_liqfrac_START.png)
![criteria_3_ok_not_optimal_temp_END.png](figures/criteria_3_ok_not_optimal_temp_END.png)
![criteria_3_ok_not_optimal_temp_MID.png](figures/criteria_3_ok_not_optimal_temp_MID.png)
![criteria_3_ok_not_optimal_temp_START.png](figures/criteria_3_ok_not_optimal_temp_START.png)