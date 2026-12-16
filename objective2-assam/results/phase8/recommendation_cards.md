# Assam — Objective 2 recommendation cards

Simulator `sim_v1_assam` (grey-box lumped tank, Hottel-Whillier-Bliss collector, active tank loss, safety shield). Designs chosen on the SELECT years 2021-2023 from a surrogate-ranked single randomised search, then confirmed in the simulator; the held-out test (2011-2015) was run once. Gain = paired useful-energy gain over the same-regime water-only tank. All figures below are simulator-confirmed; the surrogate is only a ranking aid.

## Regime 0 — central / lower Brahmaputra valley, warm subtropical, medoid ASP_0003 (27 pts)

- **Selected PCM:** savE® OM46 (Objective 1 rank 2; Tm 47.0 °C, L 177 kJ/kg, properties partly IMPUTED). PCMs within the 5 % tolerance: savE® OM46.
- **Geometry:** capsule Ø 46.1 mm, **N = 292**, **arrangement = single-layer**, derived thickness 23.0 mm, PCM loading 29.9 % of the tank, PCM mass 12.3 kg.
- **Arrangement rationale:** best gains by arrangement (this PCM) — single-layer 2.443 %, staggered 2.421 %, radial 2.423 %; spread 0.022 pp vs across-year sd 0.127 pp → NOT decisive (within weather noise).
- **Flow:** nominal 0.026 kg/s, envelope 0.010-0.050 kg/s (hydraulics never bind: Ergun ΔP ≲ 0.05 Pa; a flow optimum at an end of the range is a model artefact).
- **Simulator-confirmed (select years):** useful energy 1332 kWh/yr, solar fraction 35.6 %, paired gain 2.40 % (sd across years 0.13 pp) → meaningful benefit (gain > its own across-year sd).
- **Held-out test 2011-2015 (one-shot):** gain 2.53 %, solar fraction 36.3 %, safety violations 0.
- **Robustness (120 simulator draws):** useful energy 5/50/95 % = 1152 / 1276 / 1411 kWh; gain 5/50/95 % = 1.44 / 2.28 / 3.60 %; P(gain>0) = 1.00; P(SF ≥ 0.30) = 0.93; P(demand fully met) = 0.00 (no auxiliary heater is modelled).
- **Safety:** nominal peaks — water 2.6 K margin to the tighter limit on the select years. Robustness — P(water > 75 °C) = 0.00, P(PCM > 65 °C) = 0.00, shield active in 100 % (water) / 100 % (PCM) of draws. **An active over-temperature bypass is required in Objective 3** (the plain tank itself exceeds the PCM limit on solar input alone in these regimes).
- **Constraint margin:** the design passes the exact geometry engine (overlap, volume cap 30 %, passage ≥ 5 % void, Ergun pressure) — see `results/phase7/optimized_designs.csv` for each margin.
- **Caveats:** single randomised surrogate-ranked pass (no active learning, no NSGA-II); lumped-model uncertainty ±15 %; imputed PCM properties where flagged; no auxiliary heater and a 50 L tank / 1.5 m² collector against 300 L/day demand (solar fraction ≈ 34 %); medoid weather only; CFD (ANSYS) cross-check of the capsule melt model is a separate, later step.

## Regime 1 — upper Assam humid monsoon foothills, medoid ASP_0036 (28 pts)

- **Selected PCM:** savE® OM46 (Objective 1 rank 1; Tm 47.0 °C, L 177 kJ/kg, properties partly IMPUTED). PCMs within the 5 % tolerance: savE® OM46.
- **Geometry:** capsule Ø 45.5 mm, **N = 303**, **arrangement = single-layer**, derived thickness 22.8 mm, PCM loading 30.0 % of the tank, PCM mass 12.3 kg.
- **Arrangement rationale:** best gains by arrangement (this PCM) — single-layer 2.368 %, staggered 2.379 %, radial 2.372 %; spread 0.012 pp vs across-year sd 0.145 pp → NOT decisive (within weather noise).
- **Flow:** nominal 0.021 kg/s, envelope 0.010-0.050 kg/s (hydraulics never bind: Ergun ΔP ≲ 0.05 Pa; a flow optimum at an end of the range is a model artefact).
- **Simulator-confirmed (select years):** useful energy 1274 kWh/yr, solar fraction 36.0 %, paired gain 2.34 % (sd across years 0.15 pp) → meaningful benefit (gain > its own across-year sd).
- **Held-out test 2011-2015 (one-shot):** gain 2.38 %, solar fraction 36.6 %, safety violations 0.
- **Robustness (120 simulator draws):** useful energy 5/50/95 % = 1085 / 1223 / 1330 kWh; gain 5/50/95 % = 1.31 / 2.41 / 3.76 %; P(gain>0) = 1.00; P(SF ≥ 0.30) = 0.93; P(demand fully met) = 0.00 (no auxiliary heater is modelled).
- **Safety:** nominal peaks — water 2.6 K margin to the tighter limit on the select years. Robustness — P(water > 75 °C) = 0.00, P(PCM > 65 °C) = 0.00, shield active in 100 % (water) / 100 % (PCM) of draws. **An active over-temperature bypass is required in Objective 3** (the plain tank itself exceeds the PCM limit on solar input alone in these regimes).
- **Constraint margin:** the design passes the exact geometry engine (overlap, volume cap 30 %, passage ≥ 5 % void, Ergun pressure) — see `results/phase7/optimized_designs.csv` for each margin.
- **Caveats:** single randomised surrogate-ranked pass (no active learning, no NSGA-II); lumped-model uncertainty ±15 %; imputed PCM properties where flagged; no auxiliary heater and a 50 L tank / 1.5 m² collector against 300 L/day demand (solar fraction ≈ 34 %); medoid weather only; CFD (ANSYS) cross-check of the capsule melt model is a separate, later step.

## Regime 2 — southern / Barak Valley moderate regime, medoid ASP_0080 (25 pts)

- **Selected PCM:** savE® OM46 (Objective 1 rank 1; Tm 47.0 °C, L 177 kJ/kg, properties partly IMPUTED). PCMs within the 5 % tolerance: savE® OM46.
- **Geometry:** capsule Ø 42.1 mm, **N = 380**, **arrangement = radial**, derived thickness 21.1 mm, PCM loading 29.7 % of the tank, PCM mass 12.1 kg.
- **Arrangement rationale:** best gains by arrangement (this PCM) — single-layer 2.518 %, staggered 2.488 %, radial 2.477 %; spread 0.040 pp vs across-year sd 0.148 pp → NOT decisive (within weather noise).
- **Flow:** nominal 0.022 kg/s, envelope 0.010-0.050 kg/s (hydraulics never bind: Ergun ΔP ≲ 0.05 Pa; a flow optimum at an end of the range is a model artefact).
- **Simulator-confirmed (select years):** useful energy 1266 kWh/yr, solar fraction 35.3 %, paired gain 2.43 % (sd across years 0.15 pp) → meaningful benefit (gain > its own across-year sd).
- **Held-out test 2011-2015 (one-shot):** gain 2.56 %, solar fraction 36.2 %, safety violations 0.
- **Robustness (120 simulator draws):** useful energy 5/50/95 % = 1129 / 1230 / 1357 kWh; gain 5/50/95 % = 1.72 / 2.48 / 3.67 %; P(gain>0) = 1.00; P(SF ≥ 0.30) = 0.92; P(demand fully met) = 0.00 (no auxiliary heater is modelled).
- **Safety:** nominal peaks — water 2.6 K margin to the tighter limit on the select years. Robustness — P(water > 75 °C) = 0.00, P(PCM > 65 °C) = 0.00, shield active in 100 % (water) / 100 % (PCM) of draws. **An active over-temperature bypass is required in Objective 3** (the plain tank itself exceeds the PCM limit on solar input alone in these regimes).
- **Constraint margin:** the design passes the exact geometry engine (overlap, volume cap 30 %, passage ≥ 5 % void, Ergun pressure) — see `results/phase7/optimized_designs.csv` for each margin.
- **Caveats:** single randomised surrogate-ranked pass (no active learning, no NSGA-II); lumped-model uncertainty ±15 %; imputed PCM properties where flagged; no auxiliary heater and a 50 L tank / 1.5 m² collector against 300 L/day demand (solar fraction ≈ 34 %); medoid weather only; CFD (ANSYS) cross-check of the capsule melt model is a separate, later step.
