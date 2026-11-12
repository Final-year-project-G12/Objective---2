# Assam Objective 2 — FPC + mixed-tank simulator (Phase 3 foundation)

**Status:** foundation + accuracy review (config, weather loader, collector, tank, demand scheduling, metrics, spin-up, high-limit review, tests). One C0 30-day check has been run (`results/short_c0_30d/`). No design grid, no 10-year run, no PCM, no ANSYS.

All inputs are read from the prepared NASA POWER package `../../objective2-assam-nasapower/` (read only). Nothing outside this folder is written.

**PCM inputs (documentation only):** the evidence record for savE® OM46 and OM49 is in `docs/PCM_INPUT_SPEC_OM46_OM49.md` (machine-readable twin: `configs/pcm_input_evidence_assam.yaml`). Phase 5B readiness there is **BLOCKED**: volume expansion is imputed (NOT READY) and primary datasheet citations are missing. No simulator module reads these files.

## Run the first test

From this folder (any Python with numpy, pandas and pyyaml; `-B` prevents `.pyc` files):

```
python -B -m unittest discover -s tests -t . -v
```

## Layout

| Path | Purpose |
|---|---|
| `configs/system_assam_fpc.yaml` | Every parameter as `{value, unit, status, source}` |
| `configs/regimes_assam.yaml` | C0/C1/C2 → medoid → weather file names |
| `src/config_loader.py` | Loads configs; rejects any parameter without status/source; lists provisional ones |
| `src/io_weather.py` | Read-only weather loader + validator; joins daily mains on `ist_date` |
| `src/demand.py` | Draw scheduling on `hour_ist`; loads the frozen 100/150/200 L/day profiles |
| `src/collector_fpc.py` | HWB gain, critical irradiance, pump control, linear form |
| `src/tank_mixed.py` | Cylinder geometry, UA, one implicit sub-step (draw mixing, loss, pump-off re-solve, T_max hold) |
| `src/energy_balance.py` | Ledger: first-law closure and curtailment identity |
| `src/metrics.py` | DS_event, DS_mass, SF, E_over (separate metrics) |
| `src/simulate.py` | Hour loop (`integrate`, `run_window`), spin-up (`run_spinup`, `run_with_spinup`). Short windows only; not the grid runner |
| `src/reporting.py` | Daily aggregation of sub-step records |
| `scripts/run_short_c0.py` | The Phase 4 C0 30-day run + θ × Δt convergence study; writes `results/short_c0_30d/` (refuses to overwrite) |
| `tests/` | 127 `unittest` tests (80 from Phase 3 unchanged + accuracy, spin-up, high-limit, reporting) |

## Parameters and provenance

`PROVISIONAL` = not measured, tested or validated; it must be replaced or covered by sensitivity analysis before any result is presented as a finding.

| Parameter | Value | Status | Provenance |
|---|---|---|---|
| F_R(τα) | 0.75 | **PROVISIONAL** | User-specified. Same number as Tamil Nadu, where it is labelled only "typical FPC" (no reference). Not a measured collector property. |
| F_R·U_L | 4.5 W/m²K | **PROVISIONAL** | User-specified. Same number as Tamil Nadu ("typical", 3.5–6 range, no reference). Not measured. |
| Minimum irradiance | 10 W/m² | **PROVISIONAL** | User-specified controller heuristic; Tamil Nadu lists the same number as a "Gate 2 requirement". |
| U_tank | 0.8 W/m²K | **PROVISIONAL** | User-specified; no datasheet or insulation calculation. Same as Tamil Nadu. |
| Tank environment | ambient (T_env = T_amb) | **PROVISIONAL** | Tamil Nadu's mode. Not specified in the Phase 3 brief; decision pending. |
| Initial tank temperature | first day's mains | **PROVISIONAL** | Plan proposal, not approved (Tamil Nadu used a fixed 30 °C). No spin-up is implemented. |
| Collector area | 2 m² | first-test design value | Design variable, not an assumption. |
| Tank volume | 500 L | first-test design value | Design variable; not tied to the 200 L/day demand. |
| H/D, T_max, delivery T, cp, ρ, Δt | 2, 75 °C, 50 °C, 4186, 1000, 300 s | user-specified | Same values as Tamil Nadu except delivery T (TN: 45 °C). |

## Conventions

- **Irradiance:** `GHI_Wm2` is NASA POWER **horizontal** GHI, used directly in the HWB equation with no tilted-plane transposition. It is never called tilted irradiance.
- **Hour labels:** a row stamped HH UTC is the mean over HH:00–HH+1:00 UTC (an empirically supported assumption, not an official NASA definition). `hour_ist = (HH + 6) mod 24` labels the IST time at the interval midpoint. The 07:00 IST draw is the row `hour_ist = 7` (UTC 01, 06:30–07:30 IST), the 19:00 draw is `hour_ist = 19` (UTC 13, 18:30–19:30 IST). Each 100 kg draw is spread uniformly over that hour. **The UTC hour is never used for scheduling.**
- **Sub-step:** θ-scheme, Δt = 300 s. `numerics.theta = 1.0` is backward Euler (the specified scheme, **the default**); `theta = 0.5` is a time-centred (Crank–Nicolson) alternative. The governing equation is identical; only the time discretisation differs. Collector inlet temperature = the mixed tank temperature. The pump controller decides from the old tank temperature; the solve then re-checks the sign of Q_u and re-solves with the pump off if it would be negative.
- **Outlet temperature:** each sub-step reports its **time-mean** tank temperature (`T_out_C`), which is what the metrics use and what the energy ledger books as load energy (`ṁ·cp·(T_out − T_mains)`), so metrics and energy accounting agree. The end-of-step tank temperature is kept separately as `T_w_C`. Backward Euler's end-of-step value is a first-order, always-low estimate of the mean outlet: for a 100 kg draw from 500 L at 70 °C the error is −0.338 / −0.170 / −0.068 K at Δt = 300 / 150 / 60 s (first order). θ = 0.5 gives +0.00095 / +0.00024 / +0.00004 K (second order). The backward-Euler bias makes delivery success slightly conservative. **Switching the default to θ = 0.5 is a pending decision**; nothing was changed silently.
- **Spin-up:** the tank starts at the first day's mains temperature (provisional). The first 14 days of the window are run repeatedly, each pass starting from the previous pass's end state. **Criterion:** converged when `|T_end(block k) − T_end(block k−1)| ≤ 0.1 K` (k ≥ 2; the 0.1 K value is a provisional numerical setting). The converged end state is the initial state of the evaluation, which then covers **all** days of the window; no weather day is discarded or altered. Modes: `converge` (default, fails with `SpinupError` if not converged within `max_blocks`), `fixed`, `none`. Caveat: the converged state is the periodic response to the recycled first block, not the true state before the window.
- **High limit (75 °C) — controller assumption:** if the pump-on solution would end above the limit, the collector is **modulated** (equivalent to an ideal thermostat / duty-cycled pump) so the tank sits exactly at 75 °C. Delivered heat is `Q_u`; the collector output **available at the actual inlet temperature** is `Q_avail = a − b·T_th` (the HWB gain there); the difference is **curtailed** energy, so `E_avail = E_collector + E_curtailed` holds exactly. Not modelled: relief valve, stagnation above the limit, controller hysteresis, heat dump. Verified against an independent fine-step bang-bang thermostat (θ = 0.5 matches to 0.01 % for delivered and curtailed energy; θ = 1.0 to 0.08 %).
- **Solar fraction:** `SF = E_useful / E_ideal`, with `E_useful = Σ m·cp·(min(T_out, 50 °C) − T_mains)`; energy above 50 °C is not credited and cannot offset a shortfall elsewhere; it is reported as `E_over`.
- **Metrics:** `DS_event` (mass-weighted mean outlet temperature of each draw ≥ 50 °C) and `DS_mass` (fraction of mass delivered at ≥ 50 °C) measure delivery. `SF = 1 − E_unmet/E_ideal` measures energy, with energy above 50 °C not credited; that excess is reported as `E_over`. They are separate and can disagree.

## Known limitations of this foundation

1. The single mixed node is a pessimistic representation (no stratification; no collector thermal capacitance; flow rate does not affect gain).
2. With the default θ = 1.0, results carry the first-order time-stepping error described above (on the C0 30-day case: collector energy −0.15 % and mean event outlet −0.055 K at Δt = 300 s relative to θ = 0.5). The Δt convergence study was run on that one case only.
3. The spin-up tolerance (0.1 K), `max_blocks`, the tank environment (outdoor, `T_env = T_amb`) and the initial-state rule are provisional and pending approval.
4. Tests check hand calculations, analytic solutions, mutation sensitivity and energy closure. They do not validate the model against measured data.
5. NASA POWER limitations noted in the weather package apply (C0 cold bias ≈ −2.9 K vs ERA5, grid-cell elevation mismatch).

## Optional PCM coupling in the tank step (Phase 5B-2; provisional, energy-only)

`tank_mixed.step(..., pcm=PCMNode, UA_pcm_W_K=...)` couples a lumped PCM node (`src/pcm_node.py`) to the mixed water node. With `pcm=None` (the default) the Phase 5A water-only step runs unchanged and is bit-identical (golden snapshot `tests/data/golden_water_only_5a.json`, generated from the pre-5B-2 code by `tests/data/make_golden_water_only.py`).

- **Signed exchange X** (J per step; X > 0 charges, X < 0 discharges; never clamped) is solved implicitly: `X = dt*UA_pcm*(T_th - Tbar_p)` with the water balance carrying `-X/dt` and the PCM enthalpy `H_new = H_old + X`. `f(X) = X - dt*UA*D(X)` is strictly increasing (slope >= 1), so the root is unique and lies in `[0, X_e]` or `[X_e, 0]`, `X_e = dt*UA*D(0)`. Safeguarded Illinois/bisection root-finder in stdlib (scipy is not a project dependency). Unconditionally stable; accuracy is first order for theta = 1 (default) and second order for theta = 0.5 away from phase boundaries.
- `UA_pcm_W_K` has **no default**; there are no PCM defaults anywhere in `src/`. The caller's `PCMNode` is never mutated (the updated copy is `StepResult.pcm`).
- `EnergyLedger.closure(..., dH_pcm_J=...)` closes collector - draws - losses = d(water) + d(PCM enthalpy), with the PCM enthalpy change taken from the node.
- Not in this phase: displaced tank volume, PCM case configuration, spin-up of PCM state, runner, PCM metrics (Phase 5B-3 onward). Water mass is not reduced by the PCM yet.

## PCM displacement of tank water (Phase 5B-3; provisional, energy-only)

`Tank(..., displaced_volume_L=0.0)` (final optional parameter) removes the volume taken by the PCM from the **water**: `V_w = V_nom - D`, `M_w = rho_w*V_w`, `C_w = M_w*cp`. The nominal 500 L volume, the tank geometry, the loss area and UA_tank do **not** change. With `D = 0` (default) the water-only path is bit-identical (golden snapshot). PCM mass never adds tank capacity: the PCM enters the energy balance only through its enthalpy.

`src/pcm_volume.py` computes `D = k*V_s` from the **reported** densities only (`V_s = m/rho_s`, `V_l = m/rho_l`; no defaults; evidence-gated, read-only). Three allowance cases:

| Case | k | Meaning |
|---|---|---|
| `k1.00` | 1.00 | base: solid-volume displacement (smaller than the fully melted PCM volume: negative melt margin) |
| `k1.10` | 1.10 | sensitivity |
| `k_min` | rho_s/rho_l per PCM (OM46 1.0420, OM49 1.0462) | **mathematical minimum** holding the fully melted volume; ~0 fully melted margin; **not a safe engineering design allowance** |

**k is only a lump allowance for unmodelled shell, packing and voids. It is not a capsule thickness or a verified capsule volume.** Melt expansion is diagnostic only (`rho_s/rho_l - 1` = 4.2 % OM46, 4.6 % OM49, derived from reported densities; the imputed 13.1 % / 12.5 % values are excluded and refused by the loader). Water mass is held constant while the PCM melts (no expansion vessel, water expulsion, pressure, headspace or fill-fraction model). Not covered: PCM case matrix, UA/supercooling configuration, runner (later phases).

## PCM-aware simulation plumbing (Phase 5B-4; provisional, energy-only)

New modules only (`simulate.py`, `metrics.py`, `reporting.py`, the tank and the PCM node are unchanged):

- `src/pcm_case.py`: `PCMCase` (PCM key, mass, displacement case, UA_pcm, supercooling; no defaults) and `props_from_evidence` (read-only, `sim_input`-gated; OM49 supercooling must be one of the evidence cases 1 / 3.5 / 6 K). Cases are defined in code; YAML configuration is Phase 5B-5.
- `src/simulate_pcm.py`: `integrate_pcm` (full or lean; `pcm=None` is the plain tank), `run_spinup_pcm`, `run_with_spinup_pcm`, `decompose_baselines`.
- `src/pcm_metrics.py`: streamed metrics (same quantities as `metrics.compute_metrics`), PCM run statistics, daily tables.

Spin-up converges only when, between consecutive complete blocks, |dT_water| <= tol AND |dH_pcm| / C_water <= tol AND the PCM mode is unchanged (shared tol, 0.1 K); one further block then verifies periodicity of the combined state. Non-convergence raises `SpinupError`; `require_convergence=False` returns `converged=False` with the final errors and a warning. The PCM starts solid in equilibrium with the water. Lean mode keeps no per-sub-step record. The baseline decomposition runs the plain tank, the displaced tank with UA_pcm = 0, and the displaced tank with the active PCM on identical inputs and reports the displacement penalty, the incremental latent benefit and the net change (signed, a negative net is reported as such).

Results stay in memory; no result files are written. `T_env_C` is passed through unchanged (no tank location is chosen). UA_pcm is a case input without evidence; a software smoke test is not a physical validation. Not in this phase: the 12-case matrix, UA / supercooling configuration files, result files (Phase 5B-5).
