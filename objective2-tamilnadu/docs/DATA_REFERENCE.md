# Objective 2 — Input Data Reference

> **Updated 2026-12-03.** Current plant: 100 L tank, 2.0 m² collector, demand **175 L/day** of 45 °C water; weather roles 2016–19 explore, 2020–21 select,
> 2006–2010 one-shot test, 2022–25 report-only. The text below was written for the legacy 300 L/day plant; the current walk-through is
> `docs/OBJ2_DATA_FLOW_INPUT_TO_OUTPUT.md`.

> For the project overview, current status, and how to run things, see
> the root `README.md`. For full methodology/results history, see
> `docs/RESULTS.md` and `docs/history/`. This file
> only documents the `data/` folder's file layout (still accurate as of
> the 2026-09-17 Objective 1 refresh, with per-file notes below where a
> filename changed).

This describes every file that lands in `objective2_design_optimization/data/`
after running, **in this order**:

```
python build_input_package.py     # copies/hashes Obj1 outputs -> data/objective1/
python build_regime_weather.py    # builds per-regime weather   -> data/weather/
python build_demand_profile.py    # builds the canonical draw   -> data/demand/
```

All three scripts have a `STATE = "tamilnadu"` variable near the top.
**If you are doing a different state, change only that one line** (and
`OBJ1_ROOT` in `config.py` if your Objective 1 folder isn't named
`tamilnadu_pipeline`) — everything else, including every filename below,
follows automatically. This is the point of naming files
`{thing}_{state}.csv`: every state's teammate produces an identically
structured `data/` folder, so Objective 2's design/simulation/surrogate
code never needs to know which state it's looking at.

**Naming convention — please follow this exactly when you add your state:**
`{content}_{state}.csv`, all lowercase, state name with no spaces
(`tamilnadu`, `rajasthan`, `assam`, `uttarakhand`). Per-cluster files add
`_cluster{k}` before the extension, e.g. `weather_regime_rajasthan_cluster2_hourly.csv`. *(Rajasthan tree — **does not exist** in this Tamil Nadu repo)*

---

## `data/objective1/` — frozen copies of Objective 1 outputs

| File | Produced by (Obj1 script) | Grain | What it contains |
|---|---|---|---|
| `population_grid_points.csv` | `00a_build_population_grid.py` | 1 row/point | Sampling locations: `point_id, lat, lon, population, weight`. `weight` is that point's share of total state population covered. |
| `suntimes.csv` | `00b_build_suntimes.py` | 1 row/point/date/event | Exact UTC sunrise/solar-noon/sunset timestamps, 2016–2025. |
| `daily_aggregates_{state}.csv` | `02b_build_daily_aggregates.py` | 1 row/point/date | **Daily-resolution** weather from the full NASA POWER hourly cache: `GHI_daily_kWh, GHIcs_daily_kWh, kt_daily, Ta_mean_true, Ta_max_true, Ta_min_true, DTR_true, RH_mean_true, wind_mean_true`. This is the real daily integral, not a proxy. |
| `tier2_signature_{state}.csv` | `02b_build_daily_aggregates.py` | 1 row/point | Point-level rollup of the daily table above (annual means, HDD18/CDD24, cloudy-day run length CCI, etc.) — feeds into the climate signature below. |
| `era5_power_agreement_{state}.csv` | `03b_agreement_analysis.py` | varies | Cross-source validation stats (MBE/RMSE/Pearson r) between ERA5 and NASA POWER, per season/event — evidence the underlying weather data is trustworthy, not itself a modeling input. |
| `climate_signature_{state}.csv` | `04b_climate_signature.py` | **1 row/point** | **The main climate input for Obj2 geometry/constraint setup.** Every point's ~18-index climate fingerprint: `Ta_mean, Ta_p95, Ta_p05, DTR, GHI_daily_kWh, kt_mean, kt_std, SAI, CCI, cloudy_frac, HDD18, CDD24, RH_mean, HSI, wind_mean, seasonality, monsoon_index, elev_proxy`, plus `Tm_target_C` (constant, delivery-anchored) and `L_required_kJ_per_kg` (derived from the 300 L/day draw assumption — see `demand_profile_{state}.csv` below), plus PCA components and z-scored (`_z`) columns used only for clustering. |
| `pca_loadings.csv` | `04b_climate_signature.py` | 1 row/feature | How the PCA components in the signature file are built (diagnostic, not usually needed downstream). |
| `cluster_assignments_{state}.csv` | `05_cluster_tamilnadu.py` (or `05_cluster_regions.py` for multi-state) | **1 row/point** | Which climate regime (cluster) each point belongs to: `cluster_id` (hard label) plus `prob_cluster0...N` (soft GMM membership) and `max_membership_prob`. **This is the "Level A" assignment table** — the requested `_levelA` suffix isn't in the filename, but this *is* that file; rename it if your team wants the suffix for clarity. |
| `cluster_profiles_{state}.csv` | `05_cluster_tamilnadu.py` | **1 row/cluster** | Population-weighted mean of every signature column, per regime — `n_points`, `total_population_covered`, plus mean `Tm_target_C`, `L_required_kJ_per_kg`, `HSI`, `GHI_daily_kWh`, etc. **This is what Obj2's DOE reads to get each regime's design target.** |
| `bic_selection_{state}.csv`, `kmeans_comparison_{state}.csv` | `05_cluster_tamilnadu.py` | 1 row/K | Model-selection diagnostics (why K was chosen) — reference material, not a modeling input. |
| `pcm_database_{state}.csv` | `06_build_pcm_database.py` | 1 row/PCM | **Full property records for every candidate PCM** (not just the shortlisted ones): `name, family, Tm_C, latent_heat_kJ_kg, density_*, Cp_*, TC_W_mK, cycles_tested, supercooling_K, rho_H_MJ_m3, corrosion_class`, plus `any_property_imputed` flagging which values came from MICE/RF imputation vs. a real datasheet/paper. |
| `feasibility_survivors_by_cluster.csv` | `07_feasibility_filter.py` | 1 row/cluster/PCM | Every PCM checked against every cluster's `Tm_target`/`L_required`, with a pass/fail column per filter (melting window, latent-heat floor, cycling, supercooling, corrosion, safety) and `passes_all`. **2026-09-17: filter columns renamed to a `c1`-`c8` string scheme** (`"pass"`/`"fail"`/`"flag_..."`), see `archive/old_implementation/_archive/docs/history/16_OBJECTIVE1_DATA_REFRESH.md`. |
| `feasibility_survivors_by_cluster_kappa_calibrated.csv` *(new, 2026-09-17)* | `07_feasibility_filter.py` | 1 row/cluster/PCM | Same as above, but with a calibrated (`calibrated_kappa`) relaxation of the strict latent-heat floor — **use this file, not the plain one**, for any downstream eligibility check: the plain file's strict floor rejects every candidate given the refreshed (higher) `L_required_kJ_per_kg`, this is the pool `mcdm_topk_by_cluster.csv` itself is actually built from. |
| `mcdm_topk_by_cluster.csv` | `08_mcdm_ranking.py` | 1 row/cluster/top-3 | **The Top-3 PCM recommendation per regime** — `consensus_rank`, `name`, `Tm_C`, `latent_heat_kJ_kg`, plus each method's score (`topsis_score`, `gra_grade`, `promethee_flow`, `vikor_Q`) and `top3_inclusion_probability` from the Monte Carlo stability check. **This is what tells Obj2 which PCM(s) to design hardware for.** |
| `mcdm_full_rankings.csv` *(renamed 2026-09-17, was `mcdm_full_rankings.csv`)* | `08_mcdm_ranking.py` | 1 row/cluster/survivor | Same as `mcdm_topk_by_cluster.csv` but every feasibility survivor, not just the top 3 — useful if Obj2's DOE wants to simulate more than 3 candidates per regime. |
| `mcdm_method_agreement.csv` *(new, 2026-09-17)* | `08_mcdm_ranking.py` | 1 row/cluster | How often TOPSIS/GRA/PROMETHEE II/VIKOR agree on the Top-3 for that cluster — a consensus-quality diagnostic. |
| `monte_carlo_stability.csv` | `08_mcdm_ranking.py` | 1 row/cluster/PCM | Standalone version of the Monte Carlo columns above (inclusion probability, rank-reversal rate). |
| `physics_validation_results.csv` *(optional)* | `10_physics_validation.py` | 1 row/cluster/PCM | Simulated annual solar fraction from Obj1's own grey-box check — **only present if you've run that script.** Useful as a sanity baseline before Obj2 builds its own (higher-fidelity, geometry-aware) simulator. |
| `physics_validation_spearman.csv` *(optional)* | `10_physics_validation.py` | 1 row/cluster | Correlation between MCDM rank and simulated performance, per regime. |
| `seasonal_pcm_sensitivity_topk.csv`, `seasonal_pcm_sensitivity_summary.md` *(renamed 2026-09-17, was `level_b_seasonal_topk.csv`/`level_b_seasonal_summary.md`; script rewritten to `11_seasonal_pcm_sensitivity.py`)* | 1 row/cluster/season | Whether the Top-1 PCM changes by season within a regime. | *(old Objective 1 name — **no longer produced**)*
| `cluster_assignments_{state}_levelB.csv`, `bic_selection_{state}_levelB.csv`, `level_b_feature_importance_{state}.csv` *(new, 2026-09-17)* | `05a_level_b_regime_shift_tamilnadu.py` | varies | A separate, rewritten Level-B seasonal-regime-shift GMM analysis — distinct from the seasonal PCM sensitivity table above. |
| `recommendation_cards.md` | `09_recommendation_cards.py` | — | Human-readable summary of everything above, one card per cluster — Obj1's results section. Good for a quick sanity read, not meant to be parsed programmatically. |
| `manifest.json` | `build_input_package.py` (this project) | — | SHA-256 hash + source path of every file above, plus which files were too large to copy (hashed only — see below) and which points are each cluster's medoid. **Re-generate this any time Objective 1 is re-run**, so a stale copy is never silently used. |
| `raw_weather/power_{point_id}_{year}.json` | `01b_download_nasapower.py` (copied selectively) | full hourly | Real, unmodified NASA POWER hourly records — **only for each cluster's medoid point**, all available years. This is the raw material `build_regime_weather.py` turns into the per-regime files below. |

**Referenced-but-not-copied** (too large — hashed in `manifest.json`, read
directly from `era5_tamilnadu/data/...` if you ever need row-level access): *(Objective 1 tree as it was; path **superseded**)*
`climate_tamilnadu_points.csv` (every point × sun-event × ERA5+POWER
columns), `tamilnadu_cleaned_physical.csv` / `tamilnadu_cleaned_scaled.csv`
(the same, post-QC).

---

## `data/weather/` — per-regime representative weather (NEW, built here)

Not produced anywhere in Objective 1 — Obj1 only has per-*point* weather.
`build_regime_weather.py` picks each cluster's medoid point and produces:

| File | Grain | Columns |
|---|---|---|
| `weather_regime_{state}_cluster{k}_hourly.csv` | 1 row/hour, 1 representative year | `timestamp_utc, GHI_Wm2, GHI_clearsky_Wm2, T_amb_C, RH_pct, wind_ms, point_id, cluster_id, year`. **Real** hourly data (not a reconstructed sinusoid) from the medoid's raw NASA POWER cache — the best-covered year is picked automatically. |
| `weather_regime_{state}_cluster{k}_daily.csv` | 1 row/day, all available years | Same variables at daily resolution, straight from `daily_aggregates_{state}.csv` — use this for multi-year/multi-season DOE runs where hourly detail isn't needed. |

## `data/demand/` — canonical hot-water draw profile (NEW, built here)

| File | Grain | Columns |
|---|---|---|
| `demand_profile_{state}.csv` | 1 row/hour (0–23) | `hour, draw_fraction, draw_volume_L, draw_mass_kg`. **175 L/day total** (was 300 L/day on the legacy plant), dual morning/evening peak — chosen specifically to match `climate_signature_{state}.csv`'s own `L_required_kJ_per_kg` assumption (Avargani et al. 2021, 300 L/day), which the existing `10_physics_validation.py` script does **not** currently match (it only draws 150 kg/day — see the script's own docstring for the full explanation). **Use this file, not a hand-picked number, wherever Obj2 needs a draw schedule**, so every regime/PCM/geometry combination is evaluated against the same household. |

This is currently **one file for the whole state, applied to every
cluster/season identically** — a stated simplification, not measured
per-regime demand data. If your team gets real Indian household draw data
later, replace `build_profile()` in `build_demand_profile.py` and keep the
same output columns so nothing downstream has to change.

---

## Quick checklist for a teammate starting a new state

1. Run that state's Objective 1 pipeline (00a → 11), producing
   `data/processed/...` under their own `era5_{state}/` folder — same
   scripts, same phase order, already state-parameterized.
2. Create their own `objective2_design_optimization/` folder as a sibling
   to `era5_{state}/`.
3. Copy in `config.py`, `build_input_package.py`, `build_regime_weather.py`,
   `build_demand_profile.py` from this project unchanged.
4. Edit `OBJ1_ROOT` in `config.py` and `STATE` at the top of each build
   script to their state name.
5. Run all three build scripts in order. They'll now have a `data/`
   folder with exactly the structure documented above, ready for the
   shared Obj2 `src/design`, `src/simulation`, `src/surrogate` code to
   consume identically regardless of which state it is.

---

## What is deliberately NOT in a git clone

Added 2026-11-10. If you cloned this repository rather than copying the
author's working folder, some paths named in these documents will not be on
your disk. That is intentional, and this section says which and why, so an
absent file reads as a recorded decision rather than a broken reference.

**1. Two large Objective-1 aggregates.** Both are excluded by
`.gitignore` (`**/suntimes.csv` and the size rules):

| file | size | how to get it |
|---|---|---|
| `data/objective1/daily_aggregates_tamilnadu.csv` | 63 MB | re-run Objective 1's aggregation stage in `tamilnadu_pipeline/` |
| `data/objective1/suntimes.csv` | 81 MB | re-run Objective 1's solar-geometry stage |

Everything else in `data/objective1/` **is** committed, including
`manifest.json`. Note the consequence: `manifest.json` records a SHA-256 for
every frozen file, so on a clone two of those hashes cannot be checked until
you regenerate the two files above. The remaining 30 can.

**2. Raw weather input** (`../tamilnadu_pipeline/data/raw/`, 2.9 GB). ERA5 and
NASA POWER downloads. Re-downloadable from the sources recorded in Objective
1's own `docs/`; the processed products derived from it are committed.

**3. The bulk of `archive/`** (713 MB of its 714 MB). Retired material is kept
on disk for the record, but only its *text* ships: 157 documents, scripts and
configs, 1.2 MB. Excluded are a 223 MB OpenFOAM `run.log`, 185 MB of CSVs,
117 MB of interactive HTML and 85 MB of JSON. So a retired `.md` or `.py` that
these docs name is present in a clone; a retired result file is not.

**4. The sibling repositories.** `Github/Objective---2/` (the Rajasthan
original this method was ported from) and `Github/PCM-Selection-ML-model/`
(which holds `Github/PCM-Selection-ML-model/pcm_shared_config.py`, the real
source of `T_DELIVERY_C` and `TM_TARGET_C`) are **separate git repositories** and are not, and should not
be, nested inside this one. `docs/RAJASTHAN_METHOD_PORT_PROGRESS.md` and parts
of this file reference them as external provenance.

### Why this section exists

`scripts/g12_verify_docs.py` resolves path references against the working
tree, not against the git index. It therefore passed on the author's machine
while 79 of its 373 references resolved *only* inside the untracked
`archive/`, and would have reported them missing on a clone. Narrowing the
`archive/` rule to exclude data but keep text brought that from 79 to 23; the
23 that remain are the four categories above, which are correct to omit.
Recorded as O2-17 in `docs/CORRECTIONS.md`.
