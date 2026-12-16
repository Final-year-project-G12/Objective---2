# Objective 3 (Assam): learned charge/discharge/bypass controller

Run 2026-11-15. Code: `src/o3/` (env, wrapper, baselines), `scripts/o3/` (baselines, train, evaluate), `scripts/o3_plots.py`. Results: `results/o3/`, figures `results/plots/fig60-63`.

## Method
- **Environment.** The frozen O2 physics (`sim_v1_assam`: lumped tank, HWB collector, enthalpy PCM node, shield 72 C water / 62 C PCM), stepped once per hour. Regression test (`tests/test_o3_env.py`): with the passive action it reproduces run_case exactly (1334.5354 kWh, unmet 2279.0581 kWh).
- **Design under control.** The O2 selected design of each regime, read from the Phase 8 contract (savE OM46; single-layer R0/R1, radial R2).
- **Actions (8, discrete).** collector pump allowed on/off x PCM loop {bypass, 0.010, nominal, 0.050 kg/s}. The water shield (pump stops >= 72 C) and PCM charge block (>= 62 C) cannot be overridden by the agent.
- **Observation (13).** T_water, T_PCM, melt fraction, GHI, T_amb, T_mains, hour sin/cos, draw, GHI forecast +1/+2/+3 h, near-shield flag. **The GHI forecast is perfect (taken from the weather file); a real deployment needs a forecast, so the result is an upper bound for that input.**
- **Reward.** Hourly paired improvement of unmet delivery energy against a shadow passive-PCM tank in lock-step (x20 per kWh), minus 0.02 per water-shield hour, minus 5 per violation. The weights are our choice (documented here), not frozen by earlier work.
- **Training.** PPO (stable-baselines3 2.9.2, MLP 128x128), 1.2 M steps, 8 environments, random 14-day windows with random initial temperatures from **2016-2020 only**; 2 seeds per regime. Checkpoints every 200 k steps scored on **2021-2023 full years**; best-validation checkpoint kept (only if zero violations).
- **Test.** 2024-2025 full years, never used for training or selection. The O2 held-out years 2011-2015 were not used by O3.
- **Baselines.** water-only tank; passive PCM (O2 design); rule-based "water-first" (bypass the bed while the water is below the 45 C target and the PCM is colder than the water, i.e. do not charge the PCM before the water is hot); rule-based "discharge-only" (connect only to discharge or absorb surplus).

## Results (test years 2024-2025, mean per year)
| Regime | water-only | passive PCM | rule water-first | rule discharge-only | **PPO (2 seeds)** |
|---|---|---|---|---|---|
| 0 useful kWh | 1283.5 | 1313.6 | 1319.5 | 1314.4 | **1327.6 / 1327.6** |
| 1 useful kWh | 1232.3 | 1259.7 | 1263.8 | 1259.5 | **1272.2 / 1273.2** |
| 2 useful kWh | 1240.0 | 1270.9 | 1276.5 | 1271.5 | **1284.6 / 1284.7** |
| Gain of PPO over passive PCM (kWh/yr) | | 0 | +4.1 to +5.9 | -0.1 to +0.8 | **+12.6 to +14.0** |
| Solar fraction R0 | 0.335 | 0.352 | 0.354 | 0.353 | **0.356** |

Validation years give the same picture (+12.4 to +14.8 kWh/yr). Both seeds agree within 1 kWh/yr in every regime. **Zero safety-limit violations**, max water 72.4 C, max PCM 62.3 C (the shield thresholds).

## Interpretation (kept honest)
1. **Size of the effect.** PPO adds about 1 % useful energy (13-14 kWh/yr) over the passive PCM tank, roughly 2.5x the best hand-written rule, and 40-45 kWh/yr (~3.4 %) over a water-only tank (the passive PCM alone contributed ~30). It is a real, repeatable, but small improvement; the system is collector-limited (SF ~ 0.36).
2. **What it learned** (fig63): keep the PCM bed bypassed in the morning so the water heats first, connect the bed from ~11:00-14:00 to store surplus, switch flow levels in the evening. The pump-off actions at night are no-ops (the collector has no gain at night), not learned behaviour.
3. **Caveats.** (a) sim-to-sim: trained and tested on the same physics, so it inherits all O2 model limits (lumped, +-15 %); (b) perfect 3-hour GHI forecast; (c) hourly decisions, no pump electrical energy (not meaningful in this model); (d) reward weights are our choice; (e) the controller was tuned on 2016-2023 and tested on 2024-2025, which were also used as robustness scenario years in O2 Phase 8 (never for design or controller selection); (f) a hardware prototype or a different physics (multi-node tank) could change the benefit.
4. **Deployment note.** The shield stays as a hard, non-learned layer.

## Files
`results/o3/baselines_by_year.csv`, `ppo_eval_by_year.csv`, `o3_summary.csv`, `ppo_regime{0,1,2}_seed{1,2}/` (best_model.zip, val_curve.json, train_info.json), `train_r*_s*.log`.

---
## Addendum 2026-11-16: DQN and SAC (same environment, years, selection rule)
- **Encoding.** DQN: one discrete action out of 8 (pump on/off x 4 PCM-loop modes), 600 k steps. SAC: two continuous outputs mapped to pump on/off (a0 > 0) and the PCM-loop mode (4 equal bins of a1), 250 k steps. Both: MLP 128x128, 4 environments, 2 seeds per regime, trained on 2016-2020, checkpoints scored on 2021-2023 and rejected if they break any limit (several late DQN checkpoints did: 120-1 522 violating sub-steps, shown as red x in fig64), evaluated once on 2024-2025.
- **Seed choice.** For each agent and regime the seed with the best validation score is reported; both seeds are in `results/o3/agent_comparison_test.csv`.

| Regime | Agent (seed) | Delivered kWh/yr (gain vs passive) | Water-shield sub-steps (vs passive) | Violations |
|---|---|---|---|---|
| 0 | PPO (1) | 1327.6 (+13.9, +1.06 %) | 4,877 (-26 %) | 0 |
| 0 | DQN (1) | 1325.7 (+12.1, +0.92 %) | 3,886 (-41 %) | 0 |
| 0 | SAC (2) | 1325.8 (+12.2, +0.93 %) | 3,455 (-47 %) | 0 |
| 1 | PPO (1) | 1272.2 (+12.6, +1.00 %) | 5,683 (-16 %) | 0 |
| 1 | DQN (1) | 1266.6 (+6.9, +0.55 %) | 2,801 (-58 %) | 0 |
| 1 | SAC (2) | 1265.7 (+6.0, +0.48 %) | 3,026 (-55 %) | 0 |
| 2 | PPO (1) | 1284.6 (+13.8, +1.08 %) | 5,528 (-22 %) | 0 |
| 2 | DQN (2) | 1276.1 (+5.2, +0.41 %) | 4,700 (-34 %) | 0 |
| 2 | SAC (2) | 1280.7 (+9.8, +0.77 %) | 2,863 (-60 %) | 0 |

**Reading.** All three agents beat the passive PCM tank on delivery AND shield activity, with zero violations. PPO gives the most delivery and is the most reproducible (both seeds within 1.4 kWh/yr). SAC and DQN trade 2-8 kWh/yr of that delivery for much larger shield reductions (34-60 % vs 16-26 %), the same delivery-versus-shield trade-off seen in the other states, but with more seed spread (DQN regime 1: seed 1 +6.9, seed 2 -0.2 kWh/yr; SAC regime 1: +9.6 vs +6.0). DQN policies let the PCM reach 63.4-64.6 C in regimes 0-1 (above the 62 C shield threshold, below the 65 C hard limit). The agent to deploy depends on the weight given to shield wear, which the simulator does not price; PPO is the choice if delivery matters most, SAC if shield activity matters most. Shield activity is counted in solver sub-steps. Figures: fig64 (DQN/SAC training curves), fig65 (delivery vs shield for all agents), fig61/62 (comparison). Files: `results/o3/{dqn,sac}_regime*_seed*/`, `dqn_eval_by_year.csv`, `sac_eval_by_year.csv`, `agent_comparison_test.csv`.
