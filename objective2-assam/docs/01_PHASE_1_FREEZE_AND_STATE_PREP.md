# Phase 1 — Freeze the project and prepare Assam

**Script:** `scripts/phase1_freeze_and_prepare.py` · **Outputs:** `configs/states/assam.yaml`, `results/phase1/` · **Result:** GO — 170 PASS, 0 WARN, 0 FAIL

## What was frozen
| Item | Value |
|---|---|
| Shared system config | `system_config_shared.yaml`, version `config_v1.1_2026-09-13-safety-shield`, SHA-256 `c3990bed…4e98`. Copied unchanged from Rajasthan (the newest version; Tamil Nadu's copy is older and lacks the safety shield). 1.5 m² flat-plate collector, 50 L tank, aluminium direct encapsulation, 75 °C max water / 65 °C max PCM / 3.5 bar, 45 °C delivery, backward-Euler Δt = 150 s, active tank loss. |
| Shared design bounds | `design_bounds_shared.yaml`, version `design_bounds_assam_v2_2026-11-15_loading2-30_N600`, SHA-256 `92186990…d2d6`. d 0.02–0.08 m, **N 8–600**, flow 0.010–0.050 kg/s, arrangement ∈ {single-layer, staggered, radial}, sphere fixed; thickness = d/2 and PCM fraction derived; **loading band 2–30 %**. This widens the plan's v1 box (N 8–37, 10–20 %, archived in `configs/archive/`) — a declared Assam deviation, see `02_PHASE_2_GEOMETRY_ENGINE.md`. |
| Selection tolerance | 5 % useful energy (pre-declared, not tuned). |
| State config | `states/assam.yaml` (hash in `results/phase1/freeze_manifest.json`), built by reference to the data folders. |

## Objective 1 hand-off (version tag `o1_assam_300L_2026-11-15`)
Copied into `data/objective1/` with SHA-256 hashes and the cluster-profile fingerprint (`manifest.json`): cluster profiles, assignments, signatures, MCDM Top-3 / full rankings / Monte Carlo stability, and the 62-PCM database. O1 design basis carried forward: 300 L/day, 50 °C delivery, 6 K approach.

| Regime | Medoid | Shortlist (O1 Borda order) |
|---|---|---|
| 0 central / lower valley | ASP_0003 | savE OM49, savE OM46, n-Tricosane (C23) |
| 1 upper-Assam foothills | ASP_0036 | savE OM46, savE OM49, n-Tricosane (C23) |
| 2 Barak Valley | ASP_0080 | savE OM46, savE OM49, n-Tricosane (C23) |

RT50 (Borda #4, ≈ 73 % Monte-Carlo Top-3 inclusion in every cluster) is deliberately not in the shortlist because O2 follows the O1 Top-3 as written; it is recorded in the state config as a candidate for a Phase 8 sensitivity run.

## Weather (stop-condition checked)
Medoid hourly weather 2016–2025 from NASA POWER (`GHI`, clear-sky GHI, `T2M`, `RH2M`, `WS10M`), UTC with IST local hour. Every point-year passes the acceptance rule (≥ 98 % valid hours, no gap > 3 h): **0 missing hours, 0 filled hours**; unbroken hourly sequences (leap years included). Wrong-state protection: id prefix `ASP_`, coordinates equal to the O1 grid and inside the Assam bounding box — any violation aborts the run.

| Regime | GHI (kWh/m²/day) | Ta (°C) | RH (%) | wind (m/s) | clearness kt | mains (monthly min–max, °C) |
|---|---|---|---|---|---|---|
| 0 ASP_0003 | 4.31 | 23.2 | 78 | 1.84 | 0.78 | 9.2–22.1 |
| 1 ASP_0036 | 4.10 | 24.7 | 74 | 1.32 | 0.71 | 11.2–23.7 |
| 2 ASP_0080 | 4.17 | 24.3 | 78 | 2.40 | 0.77 | 10.5–23.1 |

Mains temperature follows the O1 convention `max(5, Ta − 6)` applied monthly (state range 9.2–23.7 °C). Year roles (design / validation / held-out) are **not** assigned yet; they must be fixed in Phase 5 before any result is seen.

## Climate-signature sanity report
`results/phase1/climate_signature_sanity_report.csv`. (a) Medoid weather vs Objective 1's own daily aggregates for the same point: GHI, Ta, RH, wind agree to ≤ 0.03 % (same source) — PASS. (b) Humid/monsoon signature: RH > 70 % at all medoids — PASS. (c) Annual GHI inside the 3.0–5.0 kWh/m²/day band for a humid cloudy state — PASS. (d) Informational: the medoid's GHI is 3–9 % above the O1 *cluster* mean (a medoid is representative, not average).

## Demand
300 L/day, hourly shape = the frozen Rajasthan profile (`data/demand/demand_profile_assam.csv`). Tamil Nadu's hourly shape differs from Rajasthan's by up to 3.3 percentage points per hour, so only the daily total is state-invariant; this choice is recorded in the state config.

## PCM property completeness
All thermophysical fields (Tm, latent heat, densities, Cp, conductivities, Tm_freezing) are present for every shortlisted PCM. **3 of 9 shortlist rows are imputed**: n-Tricosane (C23) has *all* of density, Cp, conductivity and freezing point imputed (MICE + RF + PMM), in all three regimes. This uncertainty must be propagated in the robustness phase and stated in results involving n-Tricosane.

## Open items / risks
- n-Tricosane's imputed properties (above).
- The medoid is one point per regime; an alternate/member point per regime is not yet prepared (the plan allows one where available).
- Design-year roles and the held-out lock are intentionally deferred to Phase 5.
