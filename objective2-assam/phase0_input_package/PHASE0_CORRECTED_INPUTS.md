# Assam Objective 2: Corrected Phase 0 Inputs

These are the input definitions Phase 1 must read. The audit history and the reasons for each correction are in `PHASE0_AUDIT_REPORT.md`. The machine-readable form is `o2_design_basis_assam.yaml` together with `summary/assam_o2_regime_summary.csv`.

All values come from the **final 80-point Objective 1 run** (frozen 2026-11-11, with SHA-256 checksums in `summary/phase0_file_inventory.csv`). The 129-point run is superseded and is not used.

## 1. Regimes and medoids (confirmed)

| Regime | Medoid | Lat, Lon | O1 ERA5 cell | Points | Pop. weight |
|---|---|---|---|---:|---:|
| C0 | ASP_0003 | 26.125, 91.625 | 26.25, 91.50 | 27 | 0.429 |
| C1 | ASP_0036 | 27.375, 95.125 | 27.50, 95.00 | 28 | 0.281 |
| C2 | ASP_0080 | 26.625, 90.375 | 26.75, 90.25 | 25 | 0.290 |

The medoid is the point with the minimum sum of Euclidean distances to the other points in its regime, measured on the 5 standardised GMM features. Every medoid lies exactly halfway between ERA5 grid lines. The O1 nearest-cell rule (`np.abs(lats-lat).argmin()`, with latitudes descending and longitudes ascending) therefore breaks the tie to the **north and west** cell. This was verified against the O1 NetCDF coordinates (check V18). O2 must use the same cell so that it stays comparable with O1.

## 2. Clustering findings (for the thesis text)

- Final model: GMM with K=3 and `covariance_type="diag"`, on 5 features (GHI_mean, Ta_mean, DTR, RH_mean, wind_mean), fitted on 80 points.
- **BIC does not select K=3.** BIC at K=3 is 1030.97, but K=9 (983.63), K=5 (990.94), K=4 (1008.50) and K=8 (1012.47) are all lower.
- K=3 has the best silhouette among K=2–9 (0.296; K=10 has 0.348) and the second-best Davies–Bouldin index among K≤5.
- Bootstrap stability at K=3 (500 resamples): mean ARI 0.694, median 0.725, 45.6% of runs ≥ 0.75.
- The O1 narrative statements "minimum BIC 1574.94" and "mean ARI 0.6289" are stale and must not be cited.
- The O1 regime labels (for example "High-Irradiance Warm Valley" for C1) contradict the profile values: C1 has the lowest GHI. Labels should be re-derived from `cluster_profiles_assam.csv`.

## 3. PCM inputs

- **Database:** `objective1_frozen/pcm/pcm_database_final.csv`, with 58 records, each property carrying a status of Reported, Imputed or Missing.
- **O1 deployable survivors:** relaxation round 2, Tm window 51–64 °C, on the O1 basis of 100 L/day. The same 5 PCMs survive in all 3 regimes. Values below are copied from the database without change.

| PCM | Source type | Tm °C | L kJ/kg | ρ_l kg/m³ | Cp kJ/kgK | k W/mK | Cycles | Supercool K | Imputed props | Consensus rank |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| savE® OM49 | Manufacturer | 49.0 | 224 | 780 | 2.25 | 0.30 | 1200 | 3.5 | 1 | 1 |
| n-Tricosane (C23) | Literature | 47.5 | 232 | 780* | 2.225* | 0.239* | 1216* | 2.6* | 10 | 2 |
| Paraffin/EG (85.56%) | Literature | 48.8 | 161 | 869* | 2.005* | 0.166* | 2000* | 2.2* | 10 | 3 |
| savE® OM46 | Manufacturer | 47.0 | 177 | 880 | 2.60 | 0.15 | 2000 | 2.0 | 1 | 4 |
| RT50 | Manufacturer | 48.0 | 160 | 770 | 2.00 | 0.177* | 1675* | 0.0 | 4 | 5 |

\* Imputed in O1 (`data_source_detail` = `MICE_RF_PMM_Cleaned_Dataset`), so these are not measured values.

- MCDM: TOPSIS, GRA, PROMETHEE II and VIKOR ranks plus a Borda–Copeland consensus (`mcdm_rankings_by_cluster.csv`). Monte Carlo: 5000 draws, OM49 top-1 retention 0.866 (`monte_carlo_stability_assam.csv`). Rankings and stability results are identical across regimes.
- **Use in O2:** these 5 PCMs are the O1 result, not the O2 shortlist. O2 re-screens all 58 PCMs, with Tm retargeting, for the 200 L/day basis. OM46, OM48 and OM50 are **not** preselected.

## 4. Demand (modelling assumptions)

The files are `demand/demand_profile_assam_{100,150,200}Lpd.csv`, each with 24 IST hours and columns `hour_ist, draw_fraction, draw_volume_L, draw_mass_kg`.

| Scenario | 07:00 IST | 19:00 IST | Total |
|---|---:|---:|---:|
| Baseline | 100 kg | 100 kg | 200 L/day |
| Sensitivity | 75 kg | 75 kg | 150 L/day |
| Sensitivity | 50 kg | 50 kg | 100 L/day |

Assumptions:

- Water density is taken as 1 kg/L.
- Delivery temperature is 50 °C, provisional.
- Tank volume, collector area, PCM mass, capsule count and capsule geometry are free design variables. None of them is inherited from Tamil Nadu or from O1.
- How the sensitivity scenarios are split between the two draws (equal split) is assumed and needs confirmation.

## 5. Mains-water temperature: daily-varying (decision 2)

Source: `PCM-Selection-ML-model/era5-assam/10_physics_validation.py`, function `load_era5_hourly_forcing`, lines 361–363. A copy is frozen at `objective1_frozen/provenance/10_physics_validation.py`.

```
T_amb,h   = t2m − 273.15, per IST hour (UTC + 5:30, floored to the hour)
T_mains,d = max(5.0, mean over IST calendar day d of T_amb,h − 6.0)
T_mains,h = T_mains,d for every hour h in day d
```

- O2 computes this from the continuous ERA5 hourly t2m at each medoid cell. **No interpolation is applied.** A day with a missing hour is reported and is not filled.
- The annual values (19.96 / 18.61 / 18.69 °C) are kept for reference only and are not used as forcing.
- In O1, the "−6 K" offset and the 5 °C floor are an empirical approximation with no Assam measurement behind them. This is a limitation.
- O1's tank-refill mixing rule (`Tw = 0.5·Tw + 0.5·Tmains`, lines 599/696) is tied to O1's 50 kg draw. It is **not** an O2 input.

## 6. Weather: continuous hourly ERA5 (decision 1, prepared, not executed)

The script is `scripts/prepare_era5_hourly_request.py`. It runs as a dry run by default and writes `weather/era5_hourly_request_manifest.json`.

| Item | Value |
|---|---|
| Dataset | `reanalysis-era5-single-levels`, product_type `reanalysis` (same as O1) |
| Instant vars (unit) | 2m_temperature (K), 2m_dewpoint_temperature (K), 10m_u/v_component_of_wind (m/s), total_cloud_cover (0–1), surface_pressure (Pa) |
| Accum vars (unit) | surface_solar_radiation_downwards, …_downward_clear_sky, surface_thermal_radiation_downwards (J/m² over the hour ending at valid_time), total_precipitation (m) |
| Time | all 24 UTC hours, days 01–31; 2015-12-31 (IST boundary day) plus every month from 2016-01 to 2025-12 |
| Area [N, W, S, E] | [27.5, 90.25, 26.0, 95.25], 7 × 21 = 147 cells, covering every medoid's 2×2 neighbourhood |
| Requests | 242 = (1 + 120) periods × {instant, accum}, monthly, `netcdf`, `unarchived` |
| Size | ≤ 4,464 fields per request; about 129 M values in total; estimated 0.26–0.52 GB |
| Output | `weather/raw_era5_hourly/era5_AS_medoids_hourly_YYYY_MM_{instant,accum}.nc` (never overwritten) |
| Credentials | read by `cdsapi` at run time only (`~/.cdsapirc`, environment variables, or `--cdsapirc PATH`); never copied |

Differences from O1 `01_download_era5_assam.py`:

- **time:** all 24 hours, instead of only the sun-event windows.
- **area:** the box around the three medoids, instead of the whole Assam box.
- **boundary day:** 2015-12-31 is added.
- **variable dropped:** `mean_surface_direct_short_wave_radiation_flux`. O1 requested it, but it is absent from all 120 O1 accum files, and the O2 simulator does not need it.

Pending after the download (not Phase 0 work done yet):

- Per-medoid extraction to IST hourly CSVs: GHI = ssrd / 3600, and T_amb, RH from t2m and d2m, wind from u10 and v10.
- A gap check of 87,672 hours per medoid.
- The daily T_mains series.
