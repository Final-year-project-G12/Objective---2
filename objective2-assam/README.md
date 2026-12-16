# Objective 2 — Assam (Phases 1–2)

**Objective 2 (O2):** an AI-driven design-optimisation model that determines the optimal PCM thickness, capsule arrangement, number of PCM capsules and flow rate that maximise thermal energy storage under location-specific climatic conditions.

This folder implements **Phase 1 (freeze and prepare the state)** and **Phase 2 (geometry & constraint engine)** of the Objective 2 Consolidated Plan, built directly against the *corrected* 4-variable design vector (capsule diameter, capsule count, arrangement, flow rate; PCM thickness = d/2 and PCM volume fraction are derived, never sampled). It consumes the Assam Objective 1 outputs one level up (`../data/processed/`) and was written from the Rajasthan / Tamil Nadu Objective 2 references without modifying them.

Status: **Phase 1 GO (170 checks PASS), Phase 2 gate PASS (39 tests).** Design bounds were widened for Assam (see finding 3). Phases 3–8 (simulator, verification gates, DOE, surrogate, search, robustness/hand-off) are not started.

## Layout
```
objective2-assam/
├── config.py
├── configs/
│   ├── system_config_shared.yaml   # frozen shared system (identical for all states; copied from Rajasthan v1.1, hashed)
│   ├── design_bounds_shared.yaml   # Assam v2: d 0.02-0.08 m, N 8-600, flow 0.010-0.050 kg/s, arrangement enum, 2-30 % loading band
│   ├── archive/design_bounds_plan_v1_*.yaml   # the plan's original box (N 8-37, 10-20 %), kept as a sensitivity option
│   └── states/assam.yaml           # written by Phase 1: regimes, medoid weather, O1 PCM shortlist, mains range, demand
├── data/{objective1,weather,demand}/   # frozen inputs (O1 hand-off copies + hashes, medoid hourly/daily weather 2016-2025)
├── src/
│   ├── io_utils.py                 # loaders + SHA-256 manifests
│   └── design/{schema,geometry,constraints,sampling}.py
├── scripts/
│   ├── phase1_freeze_and_prepare.py
│   └── phase2_geometry_engine_report.py
├── tests/test_geometry_engine.py   # 39 tests
├── results/phase1/, results/phase2/   # reports, CSVs, plots
└── docs/  01_PHASE_1_FREEZE_AND_STATE_PREP.md   02_PHASE_2_GEOMETRY_ENGINE.md
```

## Run (from this folder)
```
python scripts/phase2_geometry_engine_report.py
python -m pytest tests -q
python scripts/phase4_verification_gates.py
python scripts/phase5_doe.py          # slow (parallel DOE)
python scripts/phase6_surrogate.py
python scripts/phase7_search_confirm.py   # slow (~30 min)
python scripts/phase8_robustness_cards.py
python scripts/o3/evaluate.py ; python scripts/o3/evaluate_dqn_sac.py   # Objective 3 evaluation (trained PPO/DQN/SAC models are in results/o3)
# retraining (hours): python scripts/o3/train_ppo.py --cid 0 --seed 1 --steps 1500000
python make_all_plots.py              # all figures -> results/plots
```
The frozen Phase 1 inputs (`data/`, `configs/`, `results/phase1`) are shipped, so nothing above needs the Objective 1 repository.
`scripts/phase1_freeze_and_prepare.py` re-creates them and **does** need the Objective 1 repository (`PCM-Selection-Assam`) one folder above - skip it unless you rebuild the inputs.
Objective 4 (MATLAB twin) is in the sibling folder `../objective4-assam` (see its README); it reads `objective2-assam/results/phase8` and `results/o3`.

## Headline findings so far
1. **Weather and inputs are clean**: 3 medoids × 10 years × 8 760/8 784 h, 0 missing hours, medoid weather reproduces Objective 1's own daily aggregates to < 0.03 %.
2. **O1 hand-off**: Borda Top-3 per regime — Cluster 0: savE OM49, savE OM46, n-Tricosane; Clusters 1, 2: savE OM46, savE OM49, n-Tricosane (RT50, the most Monte-Carlo-robust, is *not* in the shortlist; it is flagged for a Phase 8 sensitivity run). n-Tricosane carries **imputed** thermophysical properties (all of density, Cp, TC, Tm_freezing).
3. **Bounds were widened for Assam (declared deviation).** The plan's box (N 8–37, 10–20 % loading) leaves only 10.9 % of the (d, N) space feasible (d ≳ 6.4 cm), which would starve the search. Assam uses **N 8–600 and a 2–30 % loading band** (the band of Rajasthan's approved design space, whose widened-bound study showed the 20 % cap was the only limiting bound). Diameter and flow bounds are unchanged. Result: ≈ 51–54 % of the (d, N) box is feasible, every diameter 2–8 cm is reachable, and three constraints are genuinely active (2 % floor, 30 % cap, radial passage).
4. **Arrangement now matters for feasibility, not just hydraulics**: radial packing loses a band of otherwise-valid designs to `passage_blocked` (50.8 % vs 54.1 % feasible; max loading 29.66 % vs 29.91 %). Ergun pressure drops stay ≲ 0.05 Pa (> 7×10⁶× below the 3.5 bar limit), so flow will not be limited by hydraulics; any flow optimum must come from the thermal model and an optimum at the 0.010 kg/s floor should be reported as a model artefact (the Rajasthan caveat).

## Status 2026-11-15: Objective 2 COMPLETE (Phases 1-8)
Results and honest caveats: `docs/03_PHASES_3_TO_8_RESULTS.md`; cards `results/phase8/recommendation_cards.md`; plots `results/plots/`; Obj-3 contracts `results/phase8/obj3_environment_contract_assam_regime{0,1,2}.json`. ANSYS CFD cross-check still pending (last step).

## Status 2026-11-15 (late): Objective 3 COMPLETE
PPO charge/discharge/bypass controller, 2 seeds x 3 regimes: about +13-14 kWh/yr (~1 %) over the passive O2 PCM tank on unseen 2024-2025 years, ~2.5x the best rule-based controller, 0 violations. See `docs/05_OBJECTIVE3_CONTROLLER.md`, `results/o3/`, figures fig60-63. All figures: `python make_all_plots.py`.
ANSYS CFD cross-check: in progress (`cfd_ansys/run_all_cfd.sh`, `scripts/cfd_plots.py`).

## Status 2026-11-16: Objective 3 DQN/SAC and ANSYS CFD done
DQN and SAC trained and evaluated alongside PPO (`docs/05_OBJECTIVE3_CONTROLLER.md` addendum, `results/o3/agent_comparison_test.csv`). ANSYS Fluent capsule-melt cross-check for all three regimes: `docs/06_CFD_ANSYS.md`. All figures: `python make_all_plots.py` (results/plots).
