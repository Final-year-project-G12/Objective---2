# Assam Objective 2: Phase 0 Input Audit

**Date:** 2026-11-11
**Objective 1 source:** `PCM-Selection-ML-model/era5-assam/` (read only, nothing modified)
**Structural reference:** `Objective---2/objective2-tamilnadu/`
**Status:** Objective 1 inputs are frozen and verified. **Two decisions are still open** (section 6).

The scope covers Tasks 1–3 of the Phase 0 brief. The brief text was cut off after Task 3, item 4 ("available meteorological variables").

---

## 1. Authority rule used in this audit

The Objective 1 repo contradicts itself. Its narrative files are `final_output_manifest.csv`, `final_project_output_report.txt` and `phase10_preimplementation_audit.txt`. They describe 129 grid points, medoids ASP_0012/0092/0028, "MCDM NOT PERFORMED" and "Monte Carlo SKIPPED". The **data files and the code that generates them** describe a different final state:

- 80 points
- medoids ASP_0003/0036/0080
- MCDM performed
- Monte Carlo completed with 5000 draws

`verify_phase9.py` (comment dated 2026-09-23) and `PLOTS_GUIDE.md` say the change comes from switching the GMM to `covariance_type="diag"` and rerunning the grid on 2026-10-03. **This audit treats the CSV outputs as authoritative and the narrative files as stale.** Each number below was recomputed from the data, not copied from a report.

## 2. Final three Assam regimes (Task 2)

They were computed independently by `scripts/build_phase0_package.py` using the same method as `10_physics_validation.derive_true_medoids`: the minimum sum of Euclidean distances over the 5 standardised GMM features (GHI_mean, Ta_mean, DTR, RH_mean, wind_mean). The result matches the medoids used in `physics_validation_assam.csv`.

| Regime | Medoid | Lat | Lon | Elev (m) | Points | Population | Pop. weight | Ta mean (°C) | GHI (kWh/m²/d) | RH (%) | T_mains, regime mean | T_mains, medoid |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C0 | ASP_0003 | 26.125 | 91.625 | 75 | 27 | 13.20 M | 0.429 | 25.96 | 3.95 | 76.3 | **19.96** | 20.13 |
| C1 | ASP_0036 | 27.375 | 95.125 | 150 | 28 | 8.63 M | 0.281 | 24.61 | 3.86 | 78.8 | **18.61** | 19.04 |
| C2 | ASP_0080 | 26.625 | 90.375 | 377 | 25 | 8.92 M | 0.290 | 24.69 | 4.04 | 76.4 | **18.69** | 17.64 |

T_mains = max(5, Ta_mean − 6). The bold values are the regime values in Objective 1's `swh_design_specification.csv`, and the build script checks them by assertion. The full table is in `summary/assam_o2_regime_summary.csv`.

### Comparison with the reference values in the brief: none match

| Regime | Reference medoid (lat, lon, n) | Final medoid (lat, lon, n) | Ref T_mains | Final T_mains |
|---|---|---|---:|---:|
| C0 | ASP_0012 (26.375, 92.125, 33) | ASP_0003 (26.125, 91.625, 27) | 19.89 | 19.96 |
| C1 | ASP_0092 (26.875, 94.875, 61) | ASP_0036 (27.375, 95.125, 28) | 19.10 | 18.61 |
| C2 | ASP_0028 (27.625, 94.875, 35) | ASP_0080 (26.625, 90.375, 25) | 16.59 | 18.69 |

Where the reference values come from:

- The reference coordinates match **exactly** the rows ASP_0012/0028/0092 in `population_grid_points_before_rerun.csv`, which is the 129-point grid that has been superseded.
- In the current 80-point grid, ASP_0092 does not exist. ASP_0012 and ASP_0028 do exist, but at other locations and both in C0.
- The reference T_mains values (19.89/19.10/16.59) do not appear anywhere in Objective 1. They appear only in the old `objective2-assam/configs/states/assam.yaml` (2026-09-17), which was built on the 129-point run.

### Other clustering notes

- **Regime labels:** the report labels C1 "High-Irradiance Warm Valley", but C1 actually has the lowest GHI and Ta. The text labels are not reliable, so new labels should be derived from the profile values.
- **BIC claim:** the narrative says "minimum BIC 1574.94 at K=3". In the current `gmm_k_comparison.csv`, K=3 has BIC 1030.97, which is **not** the minimum (K=9: 983.63; K=5: 990.94). K=3 does have the best silhouette for K≤9 (0.296; K=10 has 0.348) and is the most parsimonious choice. The thesis justification for K=3 needs restating.
- **Bootstrap stability:** current mean ARI is 0.694 (median 0.725, 45.6% of runs ≥ 0.75), not the 0.629 given in the narrative.
- **Medoid definition:** Tamil Nadu O2 (`build_regime_weather.py`) defines its "medoid" as the **point with the highest membership probability**. Assam O1 uses the true distance medoid. All 3 Assam medoids have membership probability ≈ 1.0, but they are still different points from the highest-probability rule. Assam should keep the O1 definition.

## 3. Objective 1 outputs (Task 1)

The complete per-file record is in `summary/phase0_file_inventory.csv`. It lists the source path, name, format, purpose, rows, bytes, modification date, role, final/superseded status, whether Objective 2 needs it, the action taken and the SHA-256. It contains:

- 31 files copied into `objective1_frozen/`, each hash-verified after copying
- 6 large files referenced by hash only
- 20 files marked superseded or stale
- 1 file excluded: `.cdsapirc`, which holds CDS API credentials

| Item | Authoritative file | Records | Status |
|---|---|---:|---|
| Grid points | `climate/population_grid_points.csv` | 80 | Final |
| Climate signatures | `climate/climate_signatures_raw.csv` | 80 × 30 | Final |
| Cluster assignments (hard + soft) | `clustering/cluster_assignments_assam.csv` | 80 | Final (K=3, diag GMM) |
| Cluster profiles | `clustering/cluster_profiles_assam.csv` | 3 | Final |
| SWH design spec | `design/swh_design_specification.csv` | 9 + 3 | Final for O1; **superseded for O2** (100 L/day, 50 kg PCM, Tm 56 °C) |
| PCM database | `pcm/pcm_database_final.csv` | **58** (58 unique) | Final |
| Feasibility screening | `pcm/pcm_feasibility_by_cluster.csv` | 522 = 58 × 3 clusters × 3 relaxation rounds | Final |
| TOPSIS / GRA / PROMETHEE II / VIKOR / Borda–Copeland | `pcm/mcdm_rankings_by_cluster.csv` | 15 = 5 × 3 | Final (all in one file) |
| Monte Carlo rank stability | `pcm/monte_carlo_stability_assam.csv` | 15, 5000 draws | Final, COMPLETED |
| Physics validation | `pcm/physics_validation_assam.csv` | 15 = 5 PCMs × 3 medoids | Final, all PASSED |

**PCM result in Objective 1.** Final relaxation round 2 used Tm 51–64 °C. It produced 5 deployable survivors that are identical in every regime:

| PCM | Tm (°C) | Consensus rank |
|---|---:|---:|
| savE® OM49 | 49 | 1 |
| n-Tricosane C23 | 47.5 | 2 |
| Paraffin/EG 85.56% | 48.8 | 3 |
| savE® OM46 | 47 | 4 |
| RT50 | 48 | 5 |

The rankings and the Monte Carlo statistics are identical across the 3 regimes. The MCDM criteria barely differentiate the regimes.

**OM48 and OM50 are not among the final Objective 1 survivors.** The "OM48/OM50/OM46" shortlist in the old O2 config came from the historical K=4 analysis.

**Physics validation (O1 basis: 100 L/day, 50 kg PCM)** gave delivery success of only 0.04–2.5% and solar fraction of 0.55–0.66. These results do not carry over to the 200 L/day O2 basis, and the screening must be rerun for that basis.

**Encoding:** the `®` in "savE®" is UTF-8. Reading these files as latin-1 garbles it, so always pass `encoding="utf-8"`.

## 4. ERA5 weather data (Task 3)

| Property | Finding |
|---|---|
| Directory | `PCM-Selection-ML-model/era5-assam/data/raw/era5/points/` |
| Files | `era5_AS_points_YYYY_MM_instant.nc` and `..._accum.nc`, 240 files (120 + 120), 489 MB |
| Coverage | 2016-01 to 2025-12, all 120 months present for both streams, no files missing (download log: 240/240) |
| Spatial | Regular 0.25° box, lat 24.00–28.25 (18), lon 89.50–96.25 (28). Medoids are taken from the nearest grid cell. |
| Instant variables | t2m (2 m temperature, K), d2m (2 m dewpoint, K), u10/v10 (10 m wind, m/s), tcc (total cloud cover, 0–1), sp (surface pressure, Pa) |
| Accumulated variables | ssrd (shortwave down, J/m²), ssrdc (clear-sky shortwave down), strd (longwave down), tp (total precipitation, m) |
| Invariant | `invariant/era5_ASM_geopotential.nc` (z) |
| Time base | UTC, `valid_time`, expver 0001 (final reanalysis) |
| **Temporal resolution** | **Hourly timestamps, but NOT continuous.** `01_download_era5_assam.py` requested only sun-event hour windows: **instant = UTC 00, 01, 04–07, 09–13, 21–23 (14 h/day)**; **accum = UTC 00, 01, 03–13, 20–23 (17 h/day)**. Every day is missing instant UTC 02, 03, 08 and 14–20 (IST ≈ 07:30–09:30, 13:30, and 19:30–02:30). |

**Consequences**

1. **No continuous 10-year hourly ERA5 series exists locally.** The "87,672 hourly steps" in the O1 physics run were reconstructed by **linear time interpolation across the gaps**. Ambient temperature was interpolated over an ≈8-hour gap overnight, which spans the 19:00 IST draw, and irradiance was interpolated before night clamping. The "0.000% SSRD conservation error" only shows that the downloaded energy was redistributed consistently. It does not show that the energy is complete.
2. **The processed tables are event-based.** The per-point parquet files hold 3 rows per day (sunrise, noon, sunset): 10,959 rows = 3,653 days × 3. `daily_aggregates_assam.csv` is daily.
3. **The old O2 Assam Phase 0 report (2026-09-09) cannot be verified.** It cites `era5-assam/data/raw/ecmwf/era5_reanalysis_2025.nc`. That file and that directory do not exist anywhere under `M:\Final_year_pro`.
4. **A complete hourly series exists from a different dataset.** NASA POWER hourly files `data/raw/nasapower/power_ASP_{0003,0036,0080}_{2016..2025}.json` exist for all three final medoids: 10 years, 8,760/8,784 h per year, no −999 fill values. Variables: ALLSKY_SFC_SW_DWN, CLRSKY_SFC_SW_DWN, T2M, RH2M, WS10M, in UTC. This is **NASA POWER, not ERA5**. It is the same source type Tamil Nadu O2 used for its hourly regime weather, although Tamil Nadu used only one year.

## 5. State of `objective2-assam/` before this package

- It contains a complete older O2 implementation (Phases 1–8, results dated 2026-09-10 to 09-14), built on the superseded 129-point / ASP_0012-0092-0028 basis at 100 L/day.
- `git status` shows its `data/` files as **deleted but not committed**, and `configs/states/assam.yaml` as modified. I did not touch these.
- Contamination still present: `data/objective1/raw_weather/power_RJP_*.json` (30 **Rajasthan** files). The deleted file list also included `*_rajasthan.csv` files.
- This package lives in a new folder, `phase0_input_package/`, so it cannot mix with any of the above.

## 6. Decisions needed before Phase 1

1. **Weather source for the 10-year hourly simulation.** Options:
   - (a) Download continuous 24 h ERA5 for the 3 medoid cells, 2016–2025. The request is small, but it needs your CDS account and runs as an outward request.
   - (b) Use the existing gap-interpolated ERA5, as Objective 1 did, and document it as a limitation.
   - (c) Use NASA POWER hourly, which is complete locally but is not ERA5.

   Option (a) is the only one that meets "actual 10-year ERA5".
2. **Regime mains temperature.** Options: the regime mean (19.96/18.61/18.69, the O1 final values), the medoid value (20.13/19.04/17.64), or the time-varying daily value as used in the O1 physics run.
3. Confirm that the reference medoids in the brief (ASP_0012/0092/0028) are superseded and that ASP_0003/0036/0080 are to be used.
4. Send the rest of the Phase 0 brief, which was cut off after Task 3, item 4.

## 7. Package layout

```
phase0_input_package/
  PHASE0_AUDIT_REPORT.md          this report
  o2_design_basis_assam.yaml      200 L/day design basis, assumptions labelled, open decisions marked
  objective1_frozen/              byte-identical copies (copy2, SHA-256 verified)
    climate/ clustering/ design/ pcm/ reports/ provenance/
  summary/
    assam_o2_regime_summary.csv   medoids, coordinates, climate, T_mains (derived, not typed)
    reference_vs_final_medoids.csv
    phase0_file_inventory.csv     full per-file audit with hashes
    build_metadata.json
  scripts/build_phase0_package.py rebuilds everything above; read only on Objective 1
```
