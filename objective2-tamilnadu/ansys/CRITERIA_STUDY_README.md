# Criteria study - what happens if the design is not the optimum?

Regime 0, PureTemp 58, 100 L tank, 2.0 m2 collector, 175 L/day. Every row is a real run of the optimiser's simulator (multi-node tank, select years 2020-21) paired with the plain-water tank; the Fluent folders show the same designs as a whole-tank discharge (capsules melted at 70 C, water 30 C, no sun).

**2-D proxy:** the planar Fluent slice draws `round(N*34/140)` capsules of inner radius `0.5*R_in` - the optimum is the existing 34-capsule / 20 mm picture. Flow rate and arrangement act in the node model only (the discharge has no flow).

| folder | R_in | N real (drawn) | PCM kg | flow | arrangement | g_window kWh/yr | % of optimal | verdict |
|---|---|---|---|---|---|---|---|---|
| [criteria_0_optimal_reference](regime0/criteria_0_optimal_reference/README.md) | 40 mm | 140 (34) | 33.4 | 0.030 | staggered | 129.3 | 100 % | OPTIMAL (this is the selected design) |
| [criteria_1_max_all](regime0/criteria_1_max_all/README.md) | 40 mm | 140 (34) | 33.4 | 0.050 | staggered | 133.8 | 104 % | tied on g_window, eliminated at S1 (more overheating) |
| [criteria_2_min_all](regime0/criteria_2_min_all/README.md) | 10 mm | 380 (92) | 1.4 | 0.010 | single-layer | 2.7 | 2 % | eliminated at Rule A (gain inside the noise band = no better than a plain tank) |
| [criteria_3_ok_not_optimal](regime0/criteria_3_ok_not_optimal/README.md) | 40 mm | 132 (32) | 31.5 | 0.030 | staggered | 127.3 | 98 % | tied on g_window, eliminated at S1 (more overheating) |
| [criteria_4_only_30_capsules](regime0/criteria_4_only_30_capsules/README.md) | 40 mm | 30 (7) | 7.2 | 0.030 | staggered | 39.8 | 31 % | works and beats plain water, but eliminated at S0 (too far below the best g_window) |
| [criteria_5_10pct_of_optimal](regime0/criteria_5_10pct_of_optimal/README.md) | 40 mm | 14 (3) | 3.3 | 0.030 | staggered | 19.7 | 15 % | eliminated at Rule A (gain inside the noise band = no better than a plain tank) |
| [criteria_6_50pct_of_optimal](regime0/criteria_6_50pct_of_optimal/README.md) | 40 mm | 70 (17) | 16.7 | 0.030 | staggered | 92.9 | 72 % | works and beats plain water, but eliminated at S0 (too far below the best g_window) |

![summary](criteria_common/SUMMARY_all_criteria.png)

Data flow of the whole objective: `../docs/OBJ2_DATA_FLOW_INPUT_TO_OUTPUT.md`.