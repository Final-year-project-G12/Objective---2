# Criteria study - what happens if the design is not the optimum?

Assam regime 1, n-Tricosane (C23), 100 L tank. Every row is a real run of the optimiser's simulator (multi-node tank, select years 2020-21) paired with the plain-water tank; the Fluent folders show the same designs as a whole-tank discharge (capsules melted at 70 C, water 30 C, no sun).

**2-D proxy:** the planar Fluent slice draws `round(N*34/104)` capsules of inner radius `0.5*R_in` - the optimum is the existing 34-capsule / 20 mm picture. Flow rate and arrangement act in the node model only (the discharge has no flow).

| folder | R_in | N real (drawn) | PCM kg | flow | arrangement | g_window kWh/yr | % of optimal | verdict |
|---|---|---|---|---|---|---|---|---|
| [criteria_0_optimal_reference](criteria_0_optimal_reference/README.md) | 30 mm | 330 (108) | 29.5 | 0.030 | single-layer | 118.6 | 100 % | OPTIMAL (this is the selected design) |
| [criteria_1_max_all](criteria_1_max_all/README.md) | 40 mm | 140 (46) | 29.9 | 0.030 | staggered | 109.7 | 93 % | statistically TIED with the optimum (gain difference -8.8 kWh is inside the 31.8 kWh band); loses the final tie-break: PCM mass 29.91 vs 29.45 kg, 140 vs 330 capsules |
| [criteria_2_min_all](criteria_2_min_all/README.md) | 10 mm | 380 (124) | 1.3 | 0.030 | single-layer | 5.8 | 5 % | eliminated at Rule A (gain inside the noise band = no better than a plain tank) |
| [criteria_3_80_capsules](criteria_3_80_capsules/README.md) | 30 mm | 80 (26) | 7.1 | 0.030 | single-layer | 35.8 | 30 % | works and beats plain water, but eliminated at S0 (too far below the best g_window) |
| [criteria_4_only_30_capsules](criteria_4_only_30_capsules/README.md) | 30 mm | 30 (10) | 2.7 | 0.030 | single-layer | 15.3 | 13 % | eliminated at Rule A (gain inside the noise band = no better than a plain tank) |
| [criteria_5_10pct_of_optimal](criteria_5_10pct_of_optimal/README.md) | 30 mm | 33 (11) | 2.9 | 0.030 | single-layer | 14.8 | 13 % | eliminated at Rule A (gain inside the noise band = no better than a plain tank) |
| [criteria_6_50pct_of_optimal](criteria_6_50pct_of_optimal/README.md) | 30 mm | 165 (54) | 14.7 | 0.030 | single-layer | 68.0 | 57 % | works and beats plain water, but eliminated at S0 (too far below the best g_window) |

![summary](criteria_common/SUMMARY_all_criteria.png)

Data flow of the whole objective: `../docs/OBJ2_DATA_FLOW_INPUT_TO_OUTPUT.md`.