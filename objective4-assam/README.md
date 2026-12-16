# Objective 4 (Assam): MATLAB software-in-the-loop digital twin

A MATLAB digital twin of the Assam PCM solar water heater (50 L tank, 1.5 m2 collector, single water node + single PCM node, savE OM46 capsules),
driven by the frozen Objective 3 controllers (PPO, SAC, DQN). Emulated validation only: no physical rig was used.
MATLAB R2024a (base MATLAB). Followed from the Tamil Nadu single-node twin; no Simulink model or generated C code (not needed, not built).

## Layout
| Path | What |
|---|---|
| `export_from_python.py` | Freezes plant parameters, 2023 weather, demand profile, PPO/SAC/DQN weights and a Python reference year into `export/` (run once). |
| `matlab/load_twin_params.m`, `pcm_plant_hour.m` | Parameters and one hour of tank + PCM + HWB collector + shield physics (independent port of Objective 2's `sim_v1_assam`). |
| `matlab/sensor_model.m`, `build_obs.m`, `policy_forward.m`, `simulate_hours.m` | Sensors (noise, dropouts, faults) -> 13-field observation -> frozen network -> safety interlock -> plant, one step per hour. |
| `matlab/run_all.m` | All experiments (validate, arms, hold, edges, faults, checks, swap). `run_all({}, c)` runs regime c; three MATLAB processes run in parallel. |
| `scripts/merge_results.py`, `scripts/o4_plots.py`, `scripts/build_portal_o4.py` | Merge per-regime tables, figures, portal entry. |
| `twin/core.py` | Python cross-check of the twin (same equations); used only to confirm the MATLAB port. |
| `results_matlab/` | Result tables (`arms_2023.csv`, `hold_test_*.csv`, `edge_cases.csv`, `sensor_faults_*.csv`, `checks.csv`, `pcm_swap.csv`, `validation_matlab_vs_python.csv`) and `plots/`. |
| `logs/` | MATLAB logs; `first_run_interlock_1K/` and `second_run/` are earlier runs with bugs that were fixed (see below). |

## Run
```
python export_from_python.py
matlab -batch "cd('matlab'); run_all({}, 0)"   % and 1, 2 in parallel
python scripts/merge_results.py && python scripts/o4_plots.py
```

## Bugs found and fixed while building (kept honest)
1. Forecast index off by one at the end of the year (MATLAB error).
2. The interlock stopped the pump 1 K before the plant shield, which made PCM + always-charge worse than the water-only tank; it is now a backstop within 1.5 K of the hard limits (75 / 65 C), above the plant shield, so it never fires in healthy operation.
3. The interlock's PCM check wrongly applied to the water-only tank (no PCM sensor); now skipped for it.
4. The weather file starts at 05:00 local time, so my "18:00" hold-test start was 22:00 local and the edge-case windows were misaligned; both are now aligned to real local hours.

## Results (replay year 2023, MATLAB twin; tables in `results_matlab/`, figures in `results_matlab/plots/`)
- **Twin vs Python (9 full-year runs):** max temperature difference 1.1e-11 C, 100 % identical actions, identical delivered energy and shield counts.
- **Arms (ideal sensors, kWh delivered to the load):** regime 0: water-only 1335.7, PCM + always charge 1368.8, PPO 1383.6, SAC 1381.8, DQN 1380.8; regime 1: 1246.8 / 1275.9 / 1289.4 / 1283.2 / 1283.1; regime 2: 1272.6 / 1304.6 / 1318.3 / 1314.8 / 1310.5. Shield activations (sub-steps): B0 7,445 / 7,307 / 7,379 -> PPO 5,750 / 6,130 / 6,012, SAC 4,333 / 3,270 / 2,969. Zero hard violations in every arm.
- **Hold time above 45 C after 18:00 (mean of 12 start days, 72 h cap):** plain tank 7.6 / 9.5 / 8.8 h, PCM + B0 27.2 / 29.2 / 30.2 h, PCM + PPO 25.0 / 27.7 / 28.2 h. The controller does not extend the hold; the PCM does.
- **Edge cases (8 cases x 4 arms x 3 regimes, 72 h):** 0 violating sub-steps.
- **Sensor faults (20 seeds, PPO):** a dead or stuck pyranometer or a 12 h blackout changes delivery by at most 0.17 kWh in 10 days; 0 violations (the PPO barely uses the irradiance reading).
- **Checks:** restart difference ~1e-12 kWh; energy residual 0.0036-0.0059 % of collector energy; zero-input drift 0.
- **PCM swap (geometry fixed, PPO trained for savE OM46):** n-Tricosane 1,343 > savE OM49 1,337 > savE OM46 1,330 > RT50 1,307 kWh/yr (mean of 3 regimes); flow x0.7-1.3 changes delivery by <= 0.05 %.
- **Videos:** five MP4s in `results_matlab/videos/` (three arms over three days, clear sky, heat wave, rain and cloud, 12 h sensor blackout), rendered by `scripts/make_videos.py` from the MATLAB twin's hourly outputs.
- **Not produced:** Simulink model, generated C code, the Amanowicz and Turski 2025 benchmark. Hold times are model values (the ANSYS check in Objective 2 shows the lumped capsule charges faster than CFD), so read them as upper bounds.
