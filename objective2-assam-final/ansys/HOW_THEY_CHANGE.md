# How the criteria change - ANSYS Fluent whole-tank discharge + node model

Capsules start melted at 70 C, tank water at 30 C, no sun, sealed tank. Fluent shows the SHAPE and TIME behaviour on a 2-D slice (drawn capsules = round(N*34/104), radius = 0.5 R_in); energy per year comes from the node model.

![comparison](criteria_common/FLUENT_comparison_all_criteria.png)

![summary](criteria_common/SUMMARY_all_criteria.png)

Interactive version: `criteria_common/CRITERIA_interactive.html`.

## 0. OPTIMAL (reference)

The O2 funnel's chosen design for regime 1 (S0/S1/S2, lowest PCM mass): 40 % PCM fraction at the cap.

Real design: R_in 30 mm, **330 capsules** (29.5 kg PCM), flow 0.0300 kg/s, single-layer. Drawn in Fluent: 108 capsules.

Node model: g_window **118.6 kWh/yr (100 % of optimal)**, overheating 648 h/yr. Verdict: OPTIMAL (this is the selected design).

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 36.33 | 47.54 | 49.77 | 0.727 | 6109 |
| 30 | 37.49 | 48.32 | 49.02 | 0.652 | 7233 |
| 45 | 38.09 | 48.65 | 48.63 | 0.614 | 7817 |
| 120 | 39.43 | 49.04 | 47.76 | 0.530 | 9113 |

![temp_START](criteria_0_optimal_reference/figures/criteria_0_optimal_reference_temp_START.png)
![temp_END](criteria_0_optimal_reference/figures/criteria_0_optimal_reference_temp_END.png)
![liqfrac_END](criteria_0_optimal_reference/figures/criteria_0_optimal_reference_liqfrac_END.png)

## 1. MAX of every parameter

Radius and PCM fraction at their upper bounds (40 mm, 40 %), densest packing; flow fixed (R6).

Real design: R_in 40 mm, **140 capsules** (29.9 kg PCM), flow 0.0300 kg/s, staggered. Drawn in Fluent: 46 capsules.

Node model: g_window **109.7 kWh/yr (93 % of optimal)**, overheating 620 h/yr. Verdict: statistically TIED with the optimum (gain difference -8.8 kWh is inside the 31.8 kWh band); loses the final tie-break: PCM mass 29.91 vs 29.45 kg, 140 vs 330 capsules.

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 33.94 | 45.77 | 50.70 | 0.786 | 4149 |
| 30 | 34.88 | 47.25 | 49.54 | 0.704 | 5140 |
| 45 | 35.38 | 47.96 | 49.08 | 0.659 | 5677 |
| 120 | 36.62 | 49.09 | 47.95 | 0.549 | 6979 |

![temp_START](criteria_1_max_all/figures/criteria_1_max_all_temp_START.png)
![temp_END](criteria_1_max_all/figures/criteria_1_max_all_temp_END.png)
![liqfrac_END](criteria_1_max_all/figures/criteria_1_max_all_liqfrac_END.png)

## 2. MIN of every parameter

Radius and PCM fraction at their lower bounds (10 mm, 2 %), loosest packing; flow fixed (R6).

Real design: R_in 10 mm, **380 capsules** (1.3 kg PCM), flow 0.0300 kg/s, single-layer. Drawn in Fluent: 124 capsules.

Node model: g_window **5.8 kWh/yr (5 % of optimal)**, overheating 922 h/yr. Verdict: eliminated at Rule A (gain inside the noise band = no better than a plain tank).

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 30.96 | 47.10 | 45.31 | 0.292 | 1214 |
| 30 | 31.08 | 46.86 | 44.28 | 0.219 | 1361 |
| 45 | 31.16 | 46.50 | 43.60 | 0.171 | 1460 |
| 120 | 31.39 | 44.27 | 41.23 | 0.034 | 1751 |

![temp_START](criteria_2_min_all/figures/criteria_2_min_all_temp_START.png)
![temp_END](criteria_2_min_all/figures/criteria_2_min_all_temp_END.png)
![liqfrac_END](criteria_2_min_all/figures/criteria_2_min_all_liqfrac_END.png)

## 3. 80 capsules

80 capsules at the optimal radius and arrangement (plan section 6 list).

Real design: R_in 30 mm, **80 capsules** (7.1 kg PCM), flow 0.0300 kg/s, single-layer. Drawn in Fluent: 26 capsules.

Node model: g_window **35.8 kWh/yr (30 % of optimal)**, overheating 852 h/yr. Verdict: works and beats plain water, but eliminated at S0 (too far below the best g_window).

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 31.27 | 47.55 | 49.56 | 0.706 | 1560 |
| 30 | 31.56 | 48.31 | 48.56 | 0.607 | 1922 |
| 45 | 31.74 | 48.63 | 47.95 | 0.549 | 2137 |
| 120 | 32.20 | 48.88 | 46.43 | 0.406 | 2712 |

![temp_START](criteria_3_80_capsules/figures/criteria_3_80_capsules_temp_START.png)
![temp_END](criteria_3_80_capsules/figures/criteria_3_80_capsules_temp_END.png)
![liqfrac_END](criteria_3_80_capsules/figures/criteria_3_80_capsules_liqfrac_END.png)

## 4. only 30 capsules

30 capsules at the optimal radius and arrangement.

Real design: R_in 30 mm, **30 capsules** (2.7 kg PCM), flow 0.0300 kg/s, single-layer. Drawn in Fluent: 10 capsules.

Node model: g_window **15.3 kWh/yr (13 % of optimal)**, overheating 856 h/yr. Verdict: eliminated at Rule A (gain inside the noise band = no better than a plain tank).

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 30.52 | 47.52 | 49.04 | 0.654 | 663 |
| 30 | 30.68 | 48.24 | 47.46 | 0.500 | 879 |
| 45 | 30.80 | 48.39 | 46.46 | 0.404 | 1025 |
| 120 | 31.11 | 47.27 | 43.08 | 0.147 | 1427 |

![temp_START](criteria_4_only_30_capsules/figures/criteria_4_only_30_capsules_temp_START.png)
![temp_END](criteria_4_only_30_capsules/figures/criteria_4_only_30_capsules_temp_END.png)
![liqfrac_END](criteria_4_only_30_capsules/figures/criteria_4_only_30_capsules_liqfrac_END.png)

## 5. 10 % of the optimal PCM

10 % of the optimal capsule count at the optimal radius and arrangement.

Real design: R_in 30 mm, **33 capsules** (2.9 kg PCM), flow 0.0300 kg/s, single-layer. Drawn in Fluent: 11 capsules.

Node model: g_window **14.8 kWh/yr (13 % of optimal)**, overheating 917 h/yr. Verdict: eliminated at Rule A (gain inside the noise band = no better than a plain tank).

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 30.56 | 47.52 | 49.11 | 0.661 | 716 |
| 30 | 30.73 | 48.23 | 47.62 | 0.516 | 939 |
| 45 | 30.85 | 48.40 | 46.69 | 0.426 | 1088 |
| 120 | 31.17 | 47.32 | 43.60 | 0.185 | 1501 |

![temp_START](criteria_5_10pct_of_optimal/figures/criteria_5_10pct_of_optimal_temp_START.png)
![temp_END](criteria_5_10pct_of_optimal/figures/criteria_5_10pct_of_optimal_temp_END.png)
![liqfrac_END](criteria_5_10pct_of_optimal/figures/criteria_5_10pct_of_optimal_liqfrac_END.png)

## 6. 50 % of the optimal PCM

50 % of the optimal capsule count at the optimal radius and arrangement.

Real design: R_in 30 mm, **165 capsules** (14.7 kg PCM), flow 0.0300 kg/s, single-layer. Drawn in Fluent: 54 capsules.

Node model: g_window **68.0 kWh/yr (57 % of optimal)**, overheating 777 h/yr. Verdict: works and beats plain water, but eliminated at S0 (too far below the best g_window).

| minute | water avg C | water max C | capsule avg C | liquid fraction | heat to water kJ/m |
|---|---|---|---|---|---|
| 0 | 30.00 | 30.00 | 70.00 | 1.000 | 0 |
| 15 | 32.72 | 47.55 | 49.70 | 0.720 | 3099 |
| 30 | 33.26 | 48.31 | 48.87 | 0.637 | 3719 |
| 45 | 33.56 | 48.64 | 48.41 | 0.592 | 4058 |
| 120 | 34.27 | 49.03 | 47.34 | 0.491 | 4869 |

![temp_START](criteria_6_50pct_of_optimal/figures/criteria_6_50pct_of_optimal_temp_START.png)
![temp_END](criteria_6_50pct_of_optimal/figures/criteria_6_50pct_of_optimal_temp_END.png)
![liqfrac_END](criteria_6_50pct_of_optimal/figures/criteria_6_50pct_of_optimal_liqfrac_END.png)

## What changes between criteria (Fluent, end of run)

| criteria | drawn capsules | water rise K | liquid fraction left | heat to water kJ/m | vs optimal |
|---|---|---|---|---|---|
| 0. OPTIMAL (reference) | 108 | 9.43 | 0.530 | 9113 | 100 % |
| 1. MAX of every parameter | 46 | 6.62 | 0.549 | 6979 | 77 % |
| 2. MIN of every parameter | 124 | 1.39 | 0.034 | 1751 | 19 % |
| 3. 80 capsules | 26 | 2.20 | 0.406 | 2712 | 30 % |
| 4. only 30 capsules | 10 | 1.11 | 0.147 | 1427 | 16 % |
| 5. 10 % of the optimal PCM | 11 | 1.17 | 0.185 | 1501 | 16 % |
| 6. 50 % of the optimal PCM | 54 | 4.27 | 0.491 | 4869 | 53 % |

Reading: more drawn capsules = more PCM area releasing latent heat = larger water temperature rise, and the optimum (34 drawn) releases the most; few capsules release little heat and finish solidifying sooner. Max-all has the same slice as the optimum (only flow differs, which acts in the node model).