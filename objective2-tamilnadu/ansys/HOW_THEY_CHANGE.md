# How the criteria change - ANSYS Fluent whole-tank discharge + node model

Capsules start melted at 70 C, tank water at 30 C, no sun, sealed tank. Fluent shows the SHAPE and TIME behaviour on a 2-D slice (drawn capsules = round(N*34/140), radius = 0.5 R_in); energy per year comes from the node model.

![comparison](criteria_common/FLUENT_comparison_all_criteria.png)

![summary](criteria_common/SUMMARY_all_criteria.png)

Interactive version: `criteria_common/CRITERIA_interactive.html`.

## 0. OPTIMAL (reference)

The Objective 2 funnel winner for regime 0 (S0/S1/S2 frozen before the select years were run).

Real design: R_in 40 mm, **140 capsules** (33.4 kg PCM), flow 0.0300 kg/s, staggered. Drawn in Fluent: 34 capsules.

Node model: g_window **129.3 kWh/yr (100 % of optimal)**, overheating 869 h/yr. Verdict: OPTIMAL (this is the selected design).

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 33.55 | 50.61 | 58.92 | 0.615 | 3977 |
| 30 | 34.55 | 53.16 | 57.52 | 0.491 | 5100 |
| 45 | 35.09 | 54.29 | 56.75 | 0.425 | 5708 |
| 60 | 35.48 | 55.04 | 56.17 | 0.379 | 6135 |

![temp_START](regime0/criteria_0_optimal_reference/figures/criteria_0_optimal_reference_temp_START.png)
![temp_END](regime0/criteria_0_optimal_reference/figures/criteria_0_optimal_reference_temp_END.png)
![liqfrac_END](regime0/criteria_0_optimal_reference/figures/criteria_0_optimal_reference_liqfrac_END.png)

## 1. MAX of every parameter

Every knob at its upper bound: R_in 40 mm, PCM fraction 40 %, flow 0.050 kg/s, staggered packing.

Real design: R_in 40 mm, **140 capsules** (33.4 kg PCM), flow 0.0500 kg/s, staggered. Drawn in Fluent: 34 capsules.

Node model: g_window **133.8 kWh/yr (104 % of optimal)**, overheating 909 h/yr. Verdict: tied on g_window, eliminated at S1 (more overheating).

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 33.55 | 50.61 | 58.92 | 0.615 | 3977 |
| 30 | 34.55 | 53.16 | 57.52 | 0.491 | 5100 |
| 45 | 35.09 | 54.29 | 56.75 | 0.425 | 5708 |
| 60 | 35.48 | 55.04 | 56.17 | 0.379 | 6135 |

![temp_START](regime0/criteria_1_max_all/figures/criteria_1_max_all_temp_START.png)
![temp_END](regime0/criteria_1_max_all/figures/criteria_1_max_all_temp_END.png)
![liqfrac_END](regime0/criteria_1_max_all/figures/criteria_1_max_all_liqfrac_END.png)

## 2. MIN of every parameter

Every knob at its lower bound: R_in 10 mm, PCM fraction 2 %, flow 0.010 kg/s, single-layer packing.

Real design: R_in 10 mm, **380 capsules** (1.4 kg PCM), flow 0.0100 kg/s, single-layer. Drawn in Fluent: 92 capsules.

Node model: g_window **2.7 kWh/yr (2 % of optimal)**, overheating 1620 h/yr. Verdict: eliminated at Rule A (gain inside the noise band = no better than a plain tank).

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 31.09 | 54.11 | 49.85 | 0.029 | 1382 |
| 30 | 31.16 | 53.50 | 47.24 | 0.003 | 1482 |
| 45 | 31.21 | 51.26 | 45.31 | 0.000 | 1535 |
| 60 | 31.23 | 48.66 | 43.82 | 0.000 | 1572 |

![temp_START](regime0/criteria_2_min_all/figures/criteria_2_min_all_temp_START.png)
![temp_END](regime0/criteria_2_min_all/figures/criteria_2_min_all_temp_END.png)
![liqfrac_END](regime0/criteria_2_min_all/figures/criteria_2_min_all_liqfrac_END.png)

## 3. NOT optimal, but working

a real evaluated candidate of the funnel pool (N = 132).

Real design: R_in 40 mm, **132 capsules** (31.5 kg PCM), flow 0.0300 kg/s, staggered. Drawn in Fluent: 32 capsules.

Node model: g_window **127.3 kWh/yr (98 % of optimal)**, overheating 943 h/yr. Verdict: tied on g_window, eliminated at S1 (more overheating).

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 33.31 | 50.66 | 58.90 | 0.614 | 3749 |
| 30 | 34.26 | 53.18 | 57.47 | 0.489 | 4822 |
| 45 | 34.78 | 54.30 | 56.67 | 0.421 | 5408 |
| 60 | 35.14 | 55.04 | 56.08 | 0.373 | 5824 |

![temp_START](regime0/criteria_3_ok_not_optimal/figures/criteria_3_ok_not_optimal_temp_START.png)
![temp_END](regime0/criteria_3_ok_not_optimal/figures/criteria_3_ok_not_optimal_temp_END.png)
![liqfrac_END](regime0/criteria_3_ok_not_optimal/figures/criteria_3_ok_not_optimal_liqfrac_END.png)

## 4. YOUR WISH: only 30 capsules

Only 30 real capsules (optimal radius, optimal flow, optimal arrangement).

Real design: R_in 40 mm, **30 capsules** (7.2 kg PCM), flow 0.0300 kg/s, staggered. Drawn in Fluent: 7 capsules.

Node model: g_window **39.8 kWh/yr (31 % of optimal)**, overheating 792 h/yr. Verdict: works and beats plain water, but eliminated at S0 (too far below the best g_window).

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 30.68 | 50.61 | 58.67 | 0.605 | 873 |
| 30 | 30.92 | 53.09 | 56.53 | 0.453 | 1177 |
| 45 | 31.08 | 54.11 | 55.21 | 0.351 | 1380 |
| 60 | 31.21 | 54.57 | 54.16 | 0.278 | 1539 |

![temp_START](regime0/criteria_4_only_30_capsules/figures/criteria_4_only_30_capsules_temp_START.png)
![temp_END](regime0/criteria_4_only_30_capsules/figures/criteria_4_only_30_capsules_temp_END.png)
![liqfrac_END](regime0/criteria_4_only_30_capsules/figures/criteria_4_only_30_capsules_liqfrac_END.png)

## 5. 10 % of the optimal PCM

N = 10 % of the optimal capsule count (14 capsules; radius, flow, arrangement kept optimal).

Real design: R_in 40 mm, **14 capsules** (3.3 kg PCM), flow 0.0300 kg/s, staggered. Drawn in Fluent: 3 capsules.

Node model: g_window **19.7 kWh/yr (15 % of optimal)**, overheating 838 h/yr. Verdict: eliminated at Rule A (gain inside the noise band = no better than a plain tank).

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 30.29 | 48.75 | 58.29 | 0.582 | 374 |
| 30 | 30.40 | 49.43 | 55.62 | 0.420 | 522 |
| 45 | 30.48 | 49.19 | 53.95 | 0.304 | 626 |
| 60 | 30.55 | 48.69 | 52.49 | 0.213 | 709 |

![temp_START](regime0/criteria_5_10pct_of_optimal/figures/criteria_5_10pct_of_optimal_temp_START.png)
![temp_END](regime0/criteria_5_10pct_of_optimal/figures/criteria_5_10pct_of_optimal_temp_END.png)
![liqfrac_END](regime0/criteria_5_10pct_of_optimal/figures/criteria_5_10pct_of_optimal_liqfrac_END.png)

## 6. 50 % of the optimal PCM

N = 50 % of the optimal capsule count (70 capsules; radius, flow, arrangement kept optimal).

Real design: R_in 40 mm, **70 capsules** (16.7 kg PCM), flow 0.0300 kg/s, staggered. Drawn in Fluent: 17 capsules.

Node model: g_window **92.9 kWh/yr (72 % of optimal)**, overheating 810 h/yr. Verdict: works and beats plain water, but eliminated at S0 (too far below the best g_window).

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 31.67 | 50.82 | 58.97 | 0.618 | 2037 |
| 30 | 32.17 | 53.30 | 57.39 | 0.492 | 2635 |
| 45 | 32.45 | 54.44 | 56.51 | 0.418 | 2985 |
| 60 | 32.67 | 55.17 | 55.83 | 0.363 | 3245 |

![temp_START](regime0/criteria_6_50pct_of_optimal/figures/criteria_6_50pct_of_optimal_temp_START.png)
![temp_END](regime0/criteria_6_50pct_of_optimal/figures/criteria_6_50pct_of_optimal_temp_END.png)
![liqfrac_END](regime0/criteria_6_50pct_of_optimal/figures/criteria_6_50pct_of_optimal_liqfrac_END.png)

## What changes between criteria (Fluent, end of run)

| criteria | drawn capsules | water rise K | liquid fraction left | heat to water kJ/m | vs optimal |
|---|---|---|---|---|---|
| 0. OPTIMAL (reference) | 34 | 5.48 | 0.379 | 6135 | 100 % |
| 1. MAX of every parameter | 34 | 5.48 | 0.379 | 6135 | 100 % |
| 2. MIN of every parameter | 92 | 1.23 | 0.000 | 1572 | 26 % |
| 3. NOT optimal, but working | 32 | 5.14 | 0.373 | 5824 | 95 % |
| 4. YOUR WISH: only 30 capsules | 7 | 1.21 | 0.278 | 1539 | 25 % |
| 5. 10 % of the optimal PCM | 3 | 0.55 | 0.213 | 709 | 12 % |
| 6. 50 % of the optimal PCM | 17 | 2.67 | 0.363 | 3245 | 53 % |

Reading: more drawn capsules = more PCM area releasing latent heat = larger water temperature rise, and the optimum (34 drawn) releases the most; few capsules release little heat and finish solidifying sooner. Max-all has the same slice as the optimum (only flow differs, which acts in the node model).