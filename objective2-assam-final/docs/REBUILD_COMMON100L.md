# Assam Objective 2 rebuild on the common 100 L plant

Decision record and level tracker. Plan: "Unified Objective 2 + Objective 3 Rebuild Plan, Four States" (Revision 14, 22 November 2026).
Started 2026-11-29. The method and code are the Rajasthan common-plant rebuild (`Objective---2` main, `objective2-rajasthan/`, itself
ported from the Uttarakhand rebuild), ported file by file. Only the state data differ: 4 regimes, 12 (regime, PCM) pairs, Assam medoids
and weather, 150 L/day. Objective 3 follows after the Objective 2 release (plan L10-L16).

## 1. What happened to the old results

Everything that was in this folder before 2026-11-29 (O2/O3 on the old K = 3 Assam Objective 1) was deleted at the user's request,
because its O1 input was wrong (K = 3 on a 5-feature matrix; the corrected O1 has K = 4). The old state is on GitHub
`Final-year-project-G12/Assam-O2-O3` at commit 43b872d and is never used here. There is no legacy lock in this tree.

## 2. Frozen decisions (plan section 0.3 rules, with the Assam choices)

| Item | Value | Source |
|---|---|---|
| Plant | 100 L tank, 2.0 m2 collector | R1 |
| Demand | **150 L/day** of 45 C water (declared deviation from R1's 100 L/day, section 8) | user, 2026-11-29 |
| Collector area basis | **open**: F_R(tau alpha) 0.75 and F_R U_L 4.5 are typical flat-plate values with no stated area basis | plan 1.1 |
| Delivery threshold | 45 C primary (selection). 50 C optional secondary report, never pooled | R2 |
| O1 basis | Option B: O1 shortlists kept unchanged (era5-assam commit 52c0eaa) | R2, decision 9 |
| Regimes | K = 4: ASP_0062 / ASP_0005 / ASP_0039 / ASP_0045; membership from O1 Level A (21 / 30 / 16 / 13 points) | L1 |
| PCMs | savE OM46, savE OM49, n-Tricosane (C23) in every regime; regime 1 ranks OM49 first | O1 MCDM |
| Mains | one constant per regime, O1's T_mains = max(5, Ta - 6): 19.68 / 20.03 / 17.65 / 18.72 C | O1 design basis |
| Year roles | 2016-2019 explore; 2020-2021 select; 2022-2025 report-only; 2006-2010 one-shot confirmatory test | R3 |
| Design box | inner radius 10-40 mm; PCM fraction 2-40 %; arrangements single-layer / staggered / radial | R4 |
| Flow | fixed at 0.030 kg/s, not a search variable | R6 |
| Stack anchor | robust objective over bottom / centre / top (mean paired gain; reject worst-anchor gain < 0 or inside the band) | R7 |
| Solver | 10-node tank; search dt 150 s; confirmation and report dt 37.5 s unless the halving gate says otherwise | R5 |
| Safety | water guard 72 C / hard 75 C; PCM guard 62 C / hard 65 C | R8 |
| Hygiene | share of days with stored water >= 60 C for >= 1 h, and the longest run without it; PCM and water-only tank | R9 |
| Method | Taguchi L9, Sobol DOE, surrogate comparison, NSGA-II + active learning, Pareto front, dense grid (rank-1 PCM), band, frozen funnel, one-shot test | R10 |
| Locks | `results/locks/o2_test_<plant hash>.lock` | R20, plan 7.5 |
| Compute | at most 3 parallel simulator workers; never alongside OpenFOAM / Fluent runs | plan 14.2 |
| CFD | both OpenFOAM and ANSYS Fluent cross-checks around the frozen design, after the O2 freeze (cross-check, not validation) | user, 2026-11-29 |

## 3. Interpretations of the plan

- **Test years:** 2006-2010 is the only test. It is unseen for Assam O2 and O3 (never used by any Assam work).
- **2006-2010 weather:** 20 files (4 medoids x 5 years) downloaded 2026-11-29 with the user's approval by
  `PCM-Selection-ML-model/era5-assam/01e_download_nasapower_medoids_2006_2010.py`: same downloader, parameters, endpoint and UTC
  standard as 2016-2025, into the same O1 raw cache. This tree reads that cache read-only (`src/weather/inventory.py` RAW_DIR).
- **PCM database:** `data/objective1/pcm_database_assam.csv` is the project-wide O2 PCM database (byte copy of the Rajasthan O2 file:
  the 55-row manufacturer database plus 7 literature rows). Its `TC_W_mK` is mean(TC_liquid, TC_solid), the O2 convention in every
  state; O1's MCDM used TC_both. Tm, latent heat, densities and Cp of the three Assam PCMs equal O1's values.
- **Regime fallback weather:** `data/weather/weather_regime_assam_cluster<c>_hourly.csv` = the medoid's 2016 file. It is only the
  default for code that does not pass weather (legacy gates, tests); every rebuild stage loads point-years through `src/weather/roles.py`.
- **Repeatability band:** recipe of section 5, frozen before any run, including the demand term. No D1-style removal.
- **Pareto front:** paired gain, overheating and PCM mass (no cost source).
- **50 C secondary:** re-run of a design with `delivery.target_temp_C` overridden to 50.

## 3b. L1 and L2 findings (2026-11-29)

- **O1 manifest** (`scripts/r1_o1_manifest.py`, `results/o1_manifest_assam.json`): the frozen copies in `data/objective1/` are
  byte-identical to era5-assam's current outputs; medoids equal `cluster_medoids_assam.csv`; each medoid is a member of its regime.
- **Weather inventory** (`data/weather/point_years/weather_inventory.csv`): 60 point-years (4 medoids x 15 years), all accepted,
  100 % valid hours, no gaps, UTC.
- **Shared NASA POWER cell (important):** NASA POWER returns the same grid cell (91.125 E, 26.375 N, 61 m) for ASP_0005 (regime 1)
  and ASP_0039 (regime 2), so their hourly files are identical in every year (all five variables). O1 separated the two regimes with
  ERA5 (0.25 deg) features and elevation (ASP_0039 is at 388 m); NASA POWER is coarser (0.5 x 0.625 deg). In O2 regime 2 therefore
  differs from regime 1 only by its mains temperature (17.65 vs 20.03 C) and PCM rank order. The member points used for the band
  (`scripts/r7_member_weather.py`) also come in shared-cell pairs: regimes 0, 1 and 3 have two members in one cell each.
  Kept as is: the protocol (medoid NASA POWER weather) is the same in every state; the finding is reported, not patched.
- **Representative explore years** (cheap fidelity, weather only; `src/design/box.py` REP_YEAR): regime 0 -> 2016, 1 -> 2017,
  2 -> 2017, 3 -> 2016 (annual GHI closest to the 2016-2019 mean).
- **Weather-only audit** (`scripts/r2_weather_audit.py`, `results/l2_weather_audit_*.csv`): the 2006-2010 test years are slightly
  sunnier than the explore years: mean annual GHI 1600 / 1603 / 1603 / 1455 kWh/m2 against 1573 / 1571 / 1571 / 1411 (+1.7 to +3.1 %),
  and about 0.4-0.7 C cooler. Nine point-years have |z| > 2.5 on at least one measure (2006 annual GHI in regimes 0 and 3, 2010 winter
  GHI, 2007/2008/2010 temperature in regime 0). Per plan 7.3 the split is kept as declared.
- **Plant hash and input manifest** (gate G0): `results/l2_input_manifest.json`, plant hash `94a3369934e2`, 67 files hashed; lock path
  `results/locks/o2_test_94a3369934e2.lock`.
- Tests: 95 pass, 5 skip (they need the L4 baseline).

## 3c. L3, L4 and L12 findings (2026-11-29)

- **L3 / G1 PASS** (`results/l3_gate.csv`): per halving the change of E_del45_window is < 0.05 % from 150 s for the PCM cases and from
  75 s for the water-only tank; the declared report step 37.5 s passes in every regime; 150 s gives the same feasibility decisions
  (PCM peak <= 62.7 C, water <= 72.6 C); energy residual 0; IS 12976 standing loss 4.8 K (20 C ambient) and 6.3 K (coldest explore
  hour, 7.5-7.7 C) against 8 K. 10 vs 20 nodes shifts the paired g_window by +4.5 to +8.1 kWh/yr (band term 3).
- **Plant scan (diagnostic, explore 2017-2018, R 40 mm / 30 % / staggered, rank-1 PCM)**: paired g_window +71 to +85 kWh/yr at
  150 L/day in regimes 0-2 and +52 in regime 3, against about +10 at 100 L/day (plain tank solar fraction 0.93-0.97 at 100 L/day,
  0.77-0.81 at 150 L/day). PCM tanks show 6-9x the water-only shield hours.
- **L4 Taguchi L9** (`results/g8_s1_*`): 2 of 9 runs are rejected by the geometry engine in every pair (10 mm / 40 % / radial and
  40 mm / 21 % / radial, passage blocked). **Correction:** the ported ANOVA (one-way SS) gave negative error SS on this unbalanced
  array (the same defect is in the Rajasthan results, `g8_s1_anova_r0_p1.csv` there, error -26.7 %); `src/optimize/anova.py` now uses
  Type II SS of an additive OLS model and the tables were recomputed from the saved rows (no re-simulation). PCM fraction explains
  45-51 % of the g_window variance, the anchor 3-6 %, radius and arrangement <= 2.3 %; screening ranks factors only.
- **L12 forecaster** (`results/l12_*`): K = 30, w = 0.25 (one pair per state, CRPS on 2020-2021, archive 2016-2019); hourly t+2..t+6 h
  released in every regime (RMSE skill vs smart persistence 0.08-0.26, CI lower bound > 0); t+1 h not released (-0.01); D+1 not released
  (skill -0.02 to -0.05 vs climatology-persistence) -> fail-safe references with validity 0. 10-90 % band coverage 73-79 %.

## 3d. Plan conformance review 2026-11-29 (user: follow the rev14 plan, not the older Assam implementation)

- **L4 one-at-a-time sensitivity table (plan L4 gate, O2-6)** was missing from the ported chain (Rajasthan deferred it to the
  supplementary stage). Run on 2026-11-29 AFTER L5-L7 had started (`scripts/l4_sensitivity.py`, `results/l4_sensitivity_r*.csv`);
  it feeds no decision. Reference design V30 (30 mm, 30 %, staggered, rank-1 PCM), explore years, 150 s. Change of paired g_window
  (kWh/yr, regimes 0/1/2/3): F_R(tau alpha) -10 % -16/-20/-18/-19, +10 % +9/+13/+12/+13; F_R U_L -20 % +6..+8, +20 % -7..-9;
  mains -2 K -6..-8, +2 K +4..+6; demand x0.8 -49/-44/-41/-30, x1.2 +14/+10/+9/+6; anchor bottom -22..-31, top +16..+23;
  latent -10 % -10..-12, +10 % +8..+11; conductivity +-20 % <= 4. Base g_window 98 / 85 / 89 / 71.
- **720-point dense grid (R10, O2-11):** the port used 240 points (8 x 10 x 3, inherited from the flow-variable era). The plan's
  720 points (16 radii x 15 fractions x 3 arrangements, rank-1 PCM, cheap fidelity) are run by `scripts/g9_s6_grid720.py`; a check
  of the search, never a selection input; the 240-point grid is kept.
- **Level order:** L7 (grid check) and L8 (CFD) are completed before the L9 one-shot test, as the roadmap requires.

## 3e. L7 selection result (2026-11-29, frozen; select years 2020-2021, full fidelity)

Band g_window (kWh/yr): 34.4 / 31.8 / 28.6 / 24.0 (demand term 31.6 / 29.1 / 25.5 / 19.5, kept as pre-registered). Cheap-vs-full
Spearman 1.00 / 0.99 / 0.99 / 1.00 (>= 0.7: the cheap screen is usable). Every finalist's worst-anchor select-year gain exceeds the
band -> recommendation **PCM in all four regimes**. Chosen (funnel S0-S2, lowest PCM mass): n-Tricosane (C23), 40 % fraction,
single-layer, R_in 30.7 / 29.9 / 30.8 / 30.6 mm, N 306 / 330 / 304 / 307 capsules, PCM 29.5 kg; g_window 125.5 / 118.6 / 113.5 / 84.1
(worst anchor 120.6 / 112.7 / 107.9 / 79.6); overheat cost +623 / +648 / +556 / +422 shield h/yr; PCM peak 62.2-62.3 C. The 40 %
fraction cap binds (fronts at the cap) -> bound-expansion diagnostic in the supplementary boundary study (O2-11).

**720-point grid check (O2-11, `results/g9_grid_check.csv`; 646 of 720 points geometry-valid, 74 rejected, all valid points
feasible):** in every regime the NSGA-II/AL front covers the dense-grid front (hypervolume ratio front/grid 1.022 / 1.040 / 1.022 /
1.030; additive epsilon <= 0 on g_window, g_annual and d_overheat) -> within the band, gate passed. Same with the earlier 240-point grid
(`g9_grid_check_240.csv`). L7 complete 2026-11-29 10:35.

## 3g. L9 one-shot 2006-2010 test (2026-11-29 22:33-23:03; lock `results/locks/o2_test_94a3369934e2.lock`, run o2test_562bca666525)

Run once after L8 (gate passed, docs/L8_CFD_CROSSCHECK.md); 12 frozen designs (the pick + the best of every other O1 PCM per regime),
37.5 s, every year x anchor (`results/o2_test_2006_2010.csv`). Chosen design, paired g_window kWh/yr mean (min over 5 years x 3
anchors): r0 125.8 (109.8), r1 122.7 (112.6), r2 118.8 (109.1), r3 91.4 (78.3) against the bands 34.4 / 31.8 / 28.6 / 24.0 ->
**PCM confirmed in every regime, every year and every anchor**. Values are at or slightly above the select-year values (the test years
are 2-3 % sunnier, L2 audit). PCM peak 62.3 C, water peak 72.3 C, no hard-limit hour. Overheat cost +517..+702 shield h/yr. The best
savE OM46 design gives +1..+5 kWh/yr more than the chosen n-Tricosane (inside the band; the frozen funnel's lowest-mass tie-break stands,
no re-selection after the test); OM49 is 11-17 kWh/yr lower.

## 3f. L8 CFD cross-check scope (plan section 6; consistency cross-check, never validation, R17)

(A) melting study around the new optimum: one capsule (median optimum inner radius 30.67 mm), solid at 30 C, 70 C water, every O1 PCM;
node model (`scripts/l8_prepare.py`), OpenFOAM v2312 axisymmetric wedge with natural convection and the node-model film h at the
design flow (plus Nu = 2 film and an ideal 70 C wall bound), Fluent 2-D half-slice (buoyancy off, Coupled p-v, first-order upwind,
2 K mushy band, 2 h at dt 4 s; one Student licence). (B) seven-criteria whole-tank discharge (Fluent 2-D proxy, 60 min, drawn capsules
round(N x 34/104) at 0.5 R_in) around the regime-1 optimum: optimal, max-all, min-all, 80 and 30 capsules, 10 % and 50 % of optimal;
kWh from the node model (`results/l8_criteria_r1.csv`: g_window 119.8 / 112.6 / 5.0 / 32.3 / 12.7 / 11.4 / 69.3); plus the optimal
discharge of regimes 0, 2, 3. Gate: Fluent / OpenFOAM consistent with the node-model ranking. Fixes found: the gmsh boundary-zone
numbering of the new capsule mesh differs from the old one (inlet 2_l_7, outlet 2_l_9, wall 2_l_8, axis 2_l_11/2_l_10/2_l_5 by
geometry); with the old mapping and SIMPLE the 70 C case diverged (T > 2000 K), with Coupled + first-order it is stable.

## 4. Search protocol (declared 2026-11-29, BEFORE any L4-L7 run; identical to Rajasthan, `src/design/box.py`)

- **Fidelities:** cheap = 150 s on the representative explore year (section 3b); full = 37.5 s on every year of the role. Screening
  (L4) uses all four explore years at 150 s; DOE, NSGA-II and the dense grid use cheap; finalists, selection, test and report years use full.
- **Cheap-vs-full acceptance:** on the finalists the Spearman correlation of the mean paired g_window, cheap against full, must be
  >= 0.7; otherwise the finalists are re-ranked at full fidelity only.
- **Robust anchor (R7):** every PCM evaluation at bottom, centre and top; objectives are means over anchors (and years); the
  worst-anchor gain is stored. The water-only twin is simulated once per year.
- **Search objectives:** maximise mean g_window and g_annual, minimise d_overheat; Pareto front reported with PCM mass. Surrogates:
  nn_ensemble, xgboost, rsm_quadratic, gp_ard, stacked, validated by 5-fold over designs and rank quality on the better half.

## 4b. Selection funnel, frozen BEFORE any select-year evaluation (`scripts/g10_select.py`, unchanged from Rajasthan)

1. Finalists: per (regime, PCM) the non-dominated feasible cheap designs (g_window, g_annual, d_overheat), thinned evenly along
   g_annual to at most 12; each re-simulated at full fidelity on 2020-2021 at all three anchors.
2. Hard constraints on the select years: PCM peak <= 65 C and water peak <= 75 C in every year at every anchor; exact geometry.
3. R7: a design is "better than water-only" only if its worst-anchor mean select-year g_window exceeds the regime band (section 5).
   If none is, the regime's recommendation is **water-only** (plan decision 4); the funnel then runs on all feasible finalists and its
   pick is recorded and tested as the "best PCM design", not as a recommendation.
4. Funnel: S0 = within band(g_window) of the best; S1 = within band(d_overheat) of the lowest overheating; S2 = within the tau_serve
   standard error of the best tau_serve gain; pick the lowest PCM mass, then fewest capsules, then the largest margin to 65 C.
5. Frozen for the test: the pick plus the best g_window design of every other O1 PCM of the regime; SHA-256 fingerprint per regime.

## 5. Repeatability band recipe (frozen before the band is computed and before any select-year evaluation, `scripts/g9_band.py`)

- **Designs:** per regime, 4 designs of the rank-1 PCM from the cheap DOE (20 / 50 / 80 % quantiles of g_annual among feasible designs
  and the best feasible g_window), centre anchor, flow 0.030, explore years 2016-2019, 150 s unless the term says otherwise. Every
  variant's water-only twin gets the same change.
- **Terms** (RMS over the 4 designs of the change in the 4-year mean paired gain against the base): 1 year scatter (per-year sd /
  sqrt 2); 2 time step 37.5 vs 18.75 s; 3 nodes 10 vs 20 at 37.5 s; 4 PCM properties (larger of latent +-10 % and conductivity
  +-20 %); 5 medoid versus the two most-populated members; 6 demand x 0.8 and x 1.2 (120 and 180 L/day); 7 mains -2 K and +2 K.
- **Band** = sqrt(sum of squares), per regime and pooled, for g_window, g_annual and d_overheat. A gain counts only if it exceeds the band.

## 6. Level tracker

| Level | Content | Status |
|---|---|---|
| L0 | decide and freeze; clear folder; new results namespace | done 2026-11-29 |
| L1 | O1 alignment (Option B, manifest hashes) | done 2026-11-29: section 3b |
| L2 | config, weather (incl. 2006-2010), year roles, locks, hashes | done 2026-11-29: section 3b |
| L3 | simulator verification (dt halving, 10 vs 20 nodes, energy closure, IS 12976 standing loss) at 150 L/day | done 2026-11-29: G1 pass (3c) |
| L4 | baselines; Taguchi L9; sensitivity table | done 2026-11-29 (3c, 3d) |
| L5 | Sobol DOE, surrogates, cheap-vs-full screen | done 2026-11-29 |
| L6 | NSGA-II + active learning; Pareto fronts | done 2026-11-29 |
| L7 | dense grid (720 points), band, funnel | done 2026-11-29 (3e) |
| L8 | CFD cross-checks: OpenFOAM and ANSYS Fluent (Tamil Nadu reference) | done 2026-11-29: gate passed (docs/L8_CFD_CROSSCHECK.md) |
| L9 | one-shot 2006-2010 test, report-only years, O3 contract | done 2026-11-29: 3g; contract 31/31 (docs/RESULTS_COMMON_PLANT.md) |
| M1 | MATLAB checkpoint | done 2026-11-29: gate PASS, 16/16 runs (results/m1_matlab/m1_gate.txt) |
| L10 | O3 stepper, safety layer, monitor | done 2026-11-29: G5 pass (energies within 6.5e-11 kWh) (docs/O3_LOG.md) |
| L11 | baselines B0-B3, near-oracle, H2, hygiene band | done 2026-11-30: no delivery headroom; B1 accepted (308 h/yr cut) |
| L12 | analog-ensemble forecaster | done 2026-11-29: K 30, w 0.25; t+2..t+6 h released, t+1 h and D+1 not |
| L13 | pre-registration | v4 hashed 2026-11-30 (docs/O3_PREREGISTRATION.md) |
| L14 | staged benchmark: stage 1 (4 alg x 5 seeds), survivors DQN + SAC, specialists, shared, R13 fine-tune | done 2026-11-30 08:49 |
| L15 | selection + bootstrap, forecast value report | done 2026-11-30: **B0 released in all 4 regimes** (DQN R13 cut not beyond band) |
| L16 | one-shot O3 test 2006-2010 (lock o3_test_94a3369934e2), stress | done 2026-11-30 09:40: B0 confirmed; stress n/a (B0 released) |
| M2 / M3 | MATLAB checkpoints | done 2026-11-30: PASS (MATLAB = Python to ~1e-12; 0 hard hours; closure 3e-11 %) |

## 6b. Implementation plan for Assam (plan rev14 levels -> scripts in this tree)

| Level | Plan steps | Assam implementation | Gate |
|---|---|---|---|
| L0 | O2-0 | folder cleared; this record; no old lock or contract | signed record |
| L1 | O2-0, sec. 3 | `r1_o1_manifest.py`: K = 4 from era5-assam 52c0eaa, labels from the code manifest (sec. 3 item 1), one mains rule max(5, Ta-6) (item 5), Option B | manifest hashed |
| L2 | O2-1, O2-2 | `src/weather/inventory.py`, `r7_member_weather.py`, `r2_weather_audit.py`; 2006-2010 fetched before L3 (R3 data gate) | G0 plant hash |
| L3 | O2-3..O2-5 | `r3_verification.py` per regime: dt 150/75/37.5/18.75, 10 vs 20 nodes, closure, IS 12976 standing loss; 2-40 % geometry | G1 |
| L4 | O2-6, O2-7 | `g8_build_plain_baseline.py`, `g8_s1_screening.py` (L9, 12 pairs, 3 anchors); `r12_plant_scan.py` diagnostic | sensitivity table, L9 ranking |
| L5 | O2-8, O2-9 | `g8_s2_doe.py` (Sobol 128, cheap), `g8_s2_repair.py`, `g8_s3_compare.py` (5 surrogate families) | cheap-vs-full rho >= 0.7 (declared) |
| L6 | O2-10 | `g9_s4_s5.py` NSGA-II + committee AL, Pareto (gain, overheat, PCM mass) | G2, front stable |
| L7 | O2-11..O2-13 | `g9_s6_grid.py` (dense grid, rank-1 PCM), `g9_band.py` (7 terms incl. demand, sec. 5), `g9_assess.py`, `g10_select.py` (funnel sec. 4b) | G3 |
| L8 | sec. 6 | after the freeze: OpenFOAM and ANSYS Fluent cross-checks around the frozen designs (user request; R19 names Fluent for Tamil Nadu only, so this is an addition, labelled "cross-check", never "validated") | consistent with node-model ranking |
| L9 | O2-14..O2-16 | `g10_test.py --confirm-run-once` (2006-2010, lock), `--report-years` (2022-2025), `build_obj3_contract_common100L` + `r24` | G4, contract hashed |
| M1 | R18 | `m1_export.py` + `matlab/m1_checkpoint.m` | figures match node model |
| L10-L16 | O3-0..O3-11 | new O3 tree on this contract: stepper 1e-9 equivalence, ENABLE/BYPASS, B0-B3 + near-oracle, H2, analog-ensemble forecaster, SAC/PPO/DQN/rec-PPO x 5 seeds, locked 2006-2010 O3 test | G5-G9 |

Assam-specific departures from rev14, all declared before any L3+ result: (1) demand 150 L/day (R1 says 100; section 8);
(2) both CFD codes at L8 (R19); (3) the pre-registered band keeps the demand term (+-20 % = 120 / 180 L/day), so the old
Assam deviation D1 is not repeated; (4) regimes 1 and 2 share one NASA POWER cell (section 3b).

## 7. Open items

- Collector parameters and area basis for 2.0 m2 (no source).
- Regimes 1 and 2 share NASA POWER weather (section 3b).
- Supplementary studies and the O2-11 bound-expansion diagnostic: docs/RESULTS_COMMON_PLANT.md (the 40 % cap does not hide a meaningful gain).

## 8. Declared deviation 2026-11-29: demand 100 -> 150 L/day

Declared BEFORE any L3-L9 result on this plant; the test years 2006-2010 were not touched (only the weather-only audit read them).

- **What changed:** `configs/states/assam.yaml` `daily_total_L` = 150; `data/demand/demand_profile_assam.csv` = the project-wide hourly
  shape (`draw_fraction`, identical to Rajasthan / Tamil Nadu) x 150 L. Tank 100 L and collector 2.0 m2 unchanged. Plan rule R1
  (100 L/day) is therefore amended for Assam.
- **Why:** user decision (2026-11-29). Rajasthan and Tamil Nadu found that at 100 L/day the plain 100 L tank meets almost all of the
  demand, so a PCM cannot add delivered energy; they moved to 175 L/day. Assam uses 150 L/day. The states are therefore not at the same
  demand; cross-state comparisons must say so.
- **Diagnostic only:** `scripts/r12_plant_scan.py` (explore years 2017-2018, fixed design) is run after this choice to show where Assam
  sits on the demand axis; it does not set the demand.
- **Honest limits:** 150 L/day on a 100 L tank is below the IS 12976:2023 1.5-2x storage guidance; the demand is a plant-definition
  choice and is disclosed in the final report.
- **Consistency check added 2026-11-30 (after all results; not the original reason, which was the user's decision):** the other states'
  175 L/day is the plan's 45 C reading of a 100 LPD unit rated at about 60 C, i.e. 100 x (60 - T_mains) / (45 - T_mains) with T_mains
  about 25 C. With Assam's own regime mains temperatures (19.7 / 20.0 / 17.7 / 18.7 C) the same conversion gives 159 / 160 / 155 /
  157 L/day (mean 158). 150 L/day is therefore about 5 % below the climate-consistent value - a rounded, slightly conservative reading,
  not an arbitrary one. For reference, the same conversion gives Rajasthan 174-179, Tamil Nadu 171-191 and Uttarakhand 140-165 L/day
  (mains as estimated in each state's own config; the estimation methods differ, e.g. Ta_mean - 6 K in Assam, Ta_mean - 2 K in
  Uttarakhand). The user confirmed 150 L/day on 2026-11-30 after seeing this comparison.
