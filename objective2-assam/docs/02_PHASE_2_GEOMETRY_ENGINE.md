# Phase 2 — Geometry & constraint engine

**Code:** `src/design/{schema,geometry,constraints,sampling}.py` · **Report:** `scripts/phase2_geometry_engine_report.py` · **Tests:** `tests/test_geometry_engine.py` (39 pass) · **Gate:** PASS

## Design vector (corrected, plan §2)
`[capsule_diameter_m, n_capsule, flow_rate_kg_s, capsule_arrangement]`, sphere fixed. **Thickness = d/2 and PCM volume fraction `N·(π/6)d³/V_tank` are derived and never sampled.**

## Bounds decision (made for Assam; plan v1 kept as a sensitivity option)
| | Plan v1 (archived) | **Assam v2 (used)** |
|---|---|---|
| Capsule diameter | 0.02–0.08 m | 0.02–0.08 m |
| Capsule count N | 8–37 | **8–600** |
| Loading band (derived) | 10–20 % | **2–30 %** |
| Flow | 0.010–0.050 kg/s | 0.010–0.050 kg/s |
| Feasible share of (d, N) box | 10.9 % (d ≳ 6.4 cm only) | **51–54 %** (all d reachable) |

Why: under plan v1 the 10 % loading floor was the *only* constraint that ever bound and ~89 % of the box was infeasible, so DOE/surrogate/search would have explored a thin sliver and the arrangement variable could not influence feasibility. Rajasthan's approved design space (2–30 % loading) came from a widened-bound study that found the 20 % cap was the only limiting bound. The plan itself (§0.2) requires re-verifying N and the loading target per arrangement rather than treating 8–37 / 10–20 % as final. This is a **declared deviation**: results for Assam are not directly comparable with a plan-v1 run unless that archived box is re-run.

## Engine (deterministic, universal across states)
1. Tank (50 L, H/D = 2) → D = 0.317 m, H = 0.634 m.
2. Sphere volume/area; PCM volume and fraction (arrangement-agnostic mass balance).
3. Arrangement-specific packing — *single-layer* (square lattice), *staggered* (hexagonal), *radial* (concentric rings) — gives capsules/layer, layers, stack height and packing void fraction, which feed the passage check and the Ergun hydraulics.
4. Hydraulics: Ergun pressure drop, particle Reynolds number, hydraulic diameter, pump power (η = 0.6).
5. One verdict + one reason code per design, precedence `bounds_violation → overlap → volume_exceeded → passage_blocked → pressure_drop_limit → flow_out_of_range` (plus `below_min_pcm_fraction` for the loading floor).
6. `sample_feasible_design()` rejection-samples inside the engine and raises rather than ever returning an infeasible design.

## Verification results (`results/phase2/`)
| Requirement | Result |
|---|---|
| ≥ 50 boundary rows per arrangement | **60 per arrangement** (48-point grid on d, N, flow + threshold probes at the loading floor/cap + 6 out-of-bounds probes) |
| Intentional failures rejected cleanly | **21 / 21** (7 reason codes × 3 arrangements, each forced with a modified tank / bounds / pressure limit; none crashed or was dropped) |
| Determinism | **201 / 201** cases byte-identical on repeat; seeded sampler reproducible over 500 draws |
| Tests | 39 passed |

## Findings (plan §0.2 — reachability checked, not assumed)
| | single-layer | staggered | radial |
|---|---|---|---|
| Feasible share of (d, N) grid (flow 0.03) | 54.1 % | 54.1 % | **50.8 %** |
| Max valid PCM fraction | 29.91 % | 29.91 % | 29.66 % |
| Valid d / N range | 0.02–0.08 m / 8–600 | same | same |
| Packing void fraction (valid designs) | 0.53–0.80 | 0.46–0.80 | 0.57–0.90 |
| Raw-draw acceptance (20 000 draws) | 45.5 % | 45.5 % | 42.9 % |
| Rejections on raw draws | 9 900 volume cap, 998 floor | same | same + 514 `passage_blocked` |

- **Three constraints are active** in the widened box: the 2 % loading floor (small d / few capsules), the 30 % cap (large d / many capsules) and, for **radial packing only**, passage blocking at high loading (e.g. d = 0.08 m: radial valid only to N = 49, the others to N = 55). Overlap and the pressure limit never trigger inside the bounds (exercised only by the forced tests).
- **Arrangement is now a real feasibility variable**, not only a hydraulics variable: radial packing excludes a band of otherwise-valid high-loading designs.
- **Hydraulics are negligible**: particle Re 4–78, worst-case Ergun ΔP 0.05 Pa, pump power ≈ 0 W, margin to the 3.5 bar limit > 7×10⁶. Flow rate will therefore not be limited by hydraulics; the optimiser's flow choice will come purely from the thermal model, and an optimum at the 0.010 kg/s floor must be reported as a **model artefact** (the same caveat the Rajasthan run documents).

## Open items for the next phases
1. Re-run the plan-v1 box as a sensitivity (archived bounds are in `configs/archive/`).
2. Pump power carries no information for this tank (≈ 0 W); do not use it as an objective.
3. Sampling in Phase 5 should be stratified by arrangement and by loading level, because uniform draws in N concentrate on the volume-capped region (≈ 50 % of raw draws are rejected for exceeding the cap).

Figures: `results/phase2/plots/` (feasibility map per arrangement, void fraction and pressure drop, rejection reasons).
