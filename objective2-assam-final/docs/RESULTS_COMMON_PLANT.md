# Assam Objective 2 - results on the common 100 L / 2.0 m2 plant (150 L/day)

Plan: Unified O2+O3 Rebuild Plan Revision 14. Decision record and every deviation: `docs/REBUILD_COMMON100L.md`. CFD cross-check:
`docs/L8_CFD_CROSSCHECK.md` and `ansys/CRITERIA_PORTAL.html`. Wording rule (R17): "best within the declared box"; simulator results,
not hardware validation; the CFD is a cross-check, never validation.

## Plant and protocol
100 L tank (H/D 2, 10 nodes), 2.0 m2 flat-plate collector, 150 L/day of 45 C water (declared deviation from 100 L/day), flow fixed at
0.030 kg/s, mains one constant per regime from O1 (19.68 / 20.03 / 17.65 / 18.72 C), PCM fraction 2-40 %, robust bottom / centre / top
capsule-stack anchor, safety guards 72 / 62 C and hard limits 75 / 65 C. Year roles: 2016-2019 explore, 2020-2021 select, 2022-2025
report-only, 2006-2010 one-shot test (lock `results/locks/o2_test_94a3369934e2.lock`). Regimes: O1 K = 4 (era5-assam 52c0eaa);
O1 shortlist savE OM46, savE OM49, n-Tricosane (C23) in every regime (Option B).

## Chain and gates
| level | result |
|---|---|
| L3 / G1 | dt halving passes at the 37.5 s report step; 150 s search keeps the feasibility decisions; closure residual 0; IS 12976 standing loss 4.8-6.3 K (< 8 K) |
| L4 | L9 screen: PCM fraction explains 45-51 % of the g_window variance (Type II ANOVA); one-at-a-time sensitivity: demand and stack anchor dominate |
| L5 | Sobol DOE 12 pairs x 128 designs; five surrogate families, CV score 0.96-0.98 (stacked best in 11 / 12) |
| L6 / G2 | NSGA-II + committee active learning; fronts stable; the 40 % fraction cap binds |
| L7 / G3 | 720-point dense grid covered by the front (hypervolume ratio 1.02-1.04, epsilon <= 0); band frozen; funnel on 2020-2021 (cheap-vs-full Spearman 0.99-1.00) |
| L8 | OpenFOAM + ANSYS Fluent (Tamil Nadu reference) cross-check: node model between the two CFD bounds; criteria ranking Spearman 0.86 |
| L9 / G4 | one-shot 2006-2010 test passed in every regime, year and anchor; report-only years 2022-2025 the same; O3 contract 31 / 31 checks |
| M1 | MATLAB R2024a checkpoint: 16 / 16 runs match the kernel (largest relative difference 1e-13), energy closure 4e-11 % |

## Frozen designs (selected on 2020-2021 before the test)
| regime (medoid) | recommendation | PCM | R_in | capsules | arrangement | PCM fraction | PCM mass |
|---|---|---|---|---|---|---|---|
| 0 sunniest (ASP_0062) | PCM | n-Tricosane (C23) | 30.7 mm | 306 | single-layer | 40 % | 29.5 kg |
| 1 largest population (ASP_0005) | PCM | n-Tricosane (C23) | 29.9 mm | 330 | single-layer | 40 % | 29.5 kg |
| 2 coolest (ASP_0039) | PCM | n-Tricosane (C23) | 30.8 mm | 304 | single-layer | 40 % | 29.5 kg |
| 3 cloudiest (ASP_0045) | PCM | n-Tricosane (C23) | 30.6 mm | 307 | single-layer | 40 % | 29.5 kg |

## Paired gain against the water-only tank (kWh/yr; g_window = extra delivered energy at >= 45 C, 18:00-09:00)
| regime | select 2020-21 | **test 2006-10 mean** | test worst year x anchor | report 2022-25 mean | band | test g_annual | test g_window at 50 C |
|---|---|---|---|---|---|---|---|
| 0 | 125.5 | **125.8** | 109.8 | 126.2 | 34.4 | 135.2 | 119.0 |
| 1 | 118.6 | **122.7** | 112.6 | 119.0 | 31.8 | 132.1 | 119.6 |
| 2 | 113.5 | **118.8** | 109.1 | 115.2 | 28.6 | 129.1 | 108.9 |
| 3 | 84.1 | **91.4** | 78.3 | 88.3 | 24.0 | 101.5 | 81.6 |

About +11 % evening / morning hot water in regimes 0-2 and +9 % in regime 3 against the water-only tank (water-only window delivery
1,060-1,150 kWh/yr).

## Costs and safety (test years)
- Overheat: +517 to +702 shield hours per year against the water-only tank.
- PCM peak 62.3 C (limit 65 C); water peak 72.3 C (limit 75 C); no hard-limit hour in any run.
- Hygiene (R9): share of days with stored water >= 60 C for >= 1 h is 0.25-0.37 with PCM against 0.35-0.63 water-only (select years).

## Why n-Tricosane and not O1's rank-1 PCM
O1 ranked savE OM46 first in regimes 0, 2, 3 (OM49 in regime 1). On the plant OM46's best design is 1-6 kWh/yr better than n-Tricosane on
the select years and 1.3-5.4 kWh/yr better on the test - far inside the 24-34 kWh/yr band, so the two are equivalent. The frozen funnel
then prefers lower overheating and the lowest PCM mass: n-Tricosane (density 797 kg/m3) holds about 3.6 kg less PCM than OM46 at the same
40 % volume. OM46 is reported as an equivalent alternative; OM49 is 11-17 kWh/yr lower. No re-selection after the test (plan).
Rajasthan and Uttarakhand also chose an O1 rank-2 PCM in one regime each.

## Supplementary studies (after the main result; never used for selection; `results/supp_*`)
- **Bound-expansion diagnostic (O2-11; the 40 % cap binds):** at the frozen radius and single-layer arrangement, 45-60 % PCM blocks the
  water passage (geometry engine; `supp_boundary_above_40pct.csv`). Over all radii the engine allows up to about 44 % single-layer and
  49-51 % staggered (`supp_boundary_max_packing.csv`). Those geometry-valid above-cap designs add only +1 to +11 kWh/yr g_window over the
  frozen 40 % designs - far inside the 24-34 kWh/yr band - for 3-9 kg more PCM (`supp_boundary_above_40pct_gain.csv`). The binding cap does
  not hide a meaningful gain.
- **One-at-a-time sensitivity of the frozen designs** (`supp_sensitivity_r*.csv`): no valid variant moves the recommendation (worst-anchor
  gain stays above the band), including collector F_R(tau alpha) -10 %, mains -4 K and GHI -15 % (largest drops -21 to -41 kWh/yr). R_in
  +0.5 mm is geometrically invalid at the 40 % cap. (The ported "recommendation_would_change" flag was inverted; fixed 2026-11-30.)
- **Plant cases, best g_window over the case grid, regimes 0/1/2/3 (kWh/yr):** 70 L/day 3/4/4/7; 100 L/day 17/16/20/18; 175 L/day
  147/150/136/105; legacy 2.5 m2 / 300 L/day 232/235/212/174; 150 L tank at 150 L/day 28/31/27/19. The PCM benefit needs a demand that
  the plain tank cannot meet: it nearly vanishes at <= 100 L/day and with a 150 L tank at 150 L/day.
- **Auxiliary heater scenario** (separate system boundary, plan 4.3): to hold 45 C, the water-only tank needs 305 / 315 / 363 / 401 kWh/yr
  of auxiliary heat (select years); the PCM tank saves 135 / 128 / 124 / 94 kWh/yr of it.

## Limits
Collector area basis open (F_R values without a stated basis); the 40 % fraction cap binds (bound-expansion diagnostic in
`results/supp_boundary_*`); regimes 1 and 2 share one NASA POWER cell; NASA POWER is reanalysis/satellite data; demand is an assumed
profile; 150 L/day on a 100 L tank is below the IS 12976 storage guidance; no hardware validation.
