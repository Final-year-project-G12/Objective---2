# Objective 2 (Assam): Phases 3-8, method and results

Run date 2026-11-15. All numbers are from `results/` in this folder (phase5..phase8, plots in `results/plots/`). Phases 1-2 are in `01_`, `02_`.

## Phase 3-4. Simulator and verification gates
`sim_v1_assam`: grey-box lumped tank (Hottel-Whillier-Bliss collector with bounded gain, active tank loss UA 2 W/K, lumped-capsule PCM melt model, safety shield forcing bypass at 72 C water / 62 C PCM, backward Euler, dt 150 s). Basis: 50 L tank, 1.5 m2 collector, 300 L/day demand, O1 top-3 PCMs. Gates (`scripts/phase4_verification_gates.py`) were passed before any DOE was run.

## Phase 5. DOE
1 574 stratified (PCM x arrangement x LHS) cases; 1 300 geometry-feasible and simulated on explore years 2016-2018 (three of five explore years, to fit the time budget); 274 rejected cases kept with reason codes. 80/20 split by complete case_id (1 037 train / 263 hold-out). Plots 01, 02.

## Phase 6. Surrogate
Hold-out R2 for gain over plain tank: ridge 0.973, **quadratic RSM 0.998 (chosen, RMSE 0.025 pp)**, extra trees 0.995, HistGB 0.997, MLP ensemble 0.996. Feasibility classifier: recall 0.996, precision 0.989, AUC 0.9996 (near-boundary recall 1.0). 0.8 % of hold-out rows lie outside the training box. Arrangement permutation importance is ~0.0007 (negligible). Plots in `results/phase6/`, plot 03.

## Phase 7. Search, confirmation, selection
Per (regime, PCM): 30 000 random feasible designs ranked by the surrogate; 214 retained candidates re-simulated on the explore years and the select years 2021-2023. Selection rule: highest paired select-year gain, PCMs within a 5 % relative tolerance on that gain, safety tie-break. Plots 04, 05.

| Regime | PCM | Arrangement | d (mm) | N | Flow (kg/s) | PCM loading | Select gain | Held-out gain (2011-15) |
|---|---|---|---|---|---|---|---|---|
| 0 | savE OM46 | single-layer | 46.1 | 292 | 0.026 | 29.9 % | 2.40 % | 2.53 % |
| 1 | savE OM46 | single-layer | 45.5 | 303 | 0.021 | 30.0 % | 2.34 % | 2.38 % |
| 2 | savE OM46 | radial | 42.1 | 380 | 0.022 | 29.7 % | 2.43 % | 2.56 % |

Thickness = d/2 (21-23 mm). Use `results/phase8/consolidated_cross_regime_table.csv` as the headline table.

## Phase 8. Held-out, robustness, cards, Objective 3 contracts
- Held-out test years 2011-2015 were run once (lock respected; `held_out_run.json`). Gains were 2.2-2.6 %, equal to or slightly above select-year gains; 0 safety violations. Plot 08.
- Robustness: 120 simulator draws per design (weather year 2016-2025, GHI, ambient, PCM latent heat/conductivity/density/Cp, demand volume/timing, mains temperature). P(gain>0) = 0.96-1.00; chosen designs 1.00. Gain 5/50/95 %: about 1.3-1.7 / 2.3-2.5 / 3.6-3.8 %. P(SF >= 0.30) = 0.92-0.93. No water >75 C or PCM >65 C violation, but the safety shield engages in 100 % of draws. Plots 06, 07.
- Cards: `results/phase8/recommendation_cards.md`. Contracts: `obj3_environment_contract_assam_regime{0,1,2}.json`.

## Findings that must be stated honestly
1. **The PCM benefit is small: about 2.0-2.6 % more useful energy than a water-only tank**, because the frozen 50 L / 1.5 m2 system is collector-limited (solar fraction about 35 %).
2. **Arrangement is not decisive.** The spread between arrangements (0.01-0.04 pp) is far below across-year sd (0.13-0.15 pp). The arrangement shown in the table is what the search produced, not a physical proof; treat the three as equivalent in this model.
3. **Every design sits at the 30 % PCM loading cap**, so the cap, not an interior optimum, determines the result. The number of capsules is mostly a way to reach that loading.
4. **Flow rate is not meaningfully optimised**: Ergun pressure drop is below 0.05 Pa, so hydraulics never bind and flow optima at the end of the range are a model artefact.
5. The PCM benefit scores are within lumped-model uncertainty of +-15 %; thus confidence in ranking among PCMs within one regime is limited (OM46 within 5 % tolerance of none of the others, but n-Tricosane has imputed properties and wider robustness spread, 5th percentile gain about 0.1-0.3 %).
6. DOE and search use three explore years (2016-2018) rather than five; a single randomised surrogate-ranked pass (no active learning/NSGA-II); medoid weather only; no auxiliary heater, so P(demand fully met) = 0.
7. Design bounds were widened (see `configs/design_bounds_shared.yaml`, archive of the plan v1 bounds in `configs/archive/`).
8. The safety shield engages in every scenario, so an active over-temperature bypass is required in Objective 3. This is why Objective 3 is meaningful.
9. CFD cross-check (ANSYS Fluent) is pending and is not part of these results.
