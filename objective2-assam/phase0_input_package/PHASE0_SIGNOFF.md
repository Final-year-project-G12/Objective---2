# Assam Objective 2: Phase 0 Sign-off

**Date:** 2026-11-11
**Verdict:** **NOT YET SIGNED OFF. Blocked on the ERA5 hourly download (V19).** All other Phase 0 inputs are frozen and validated.

Evidence is in `summary/phase0_validation_results.csv`, produced by `scripts/validate_phase0_package.py` (read only; it can be rerun).

## Passed checks

| ID | Check |
|---|---|
| V01 | 31 frozen copies match their inventory SHA-256 |
| V02 | 31 Objective 1 sources unchanged since the freeze |
| V03 | 5 referenced large files and the aggregate hash of the 240 ERA5 files unchanged |
| V04 | 80 points, K=3, sizes 27/28/25, IDs consistent across grid, signatures and assignments |
| V05 | Medoids ASP_0003/0036/0080 agree three ways: recomputed, grid coordinates, O1 physics run |
| V06 | Regime summary agrees with the recomputed medoids |
| V07 | PCM database has 58 records, each with a unique ID and name |
| V08 | Feasibility audit has 522 rows = 58 × 3 clusters × 3 relaxation rounds |
| V09 | The same 5 survivors appear in MCDM, Monte Carlo and physics, and all are in the database |
| V10 | TOPSIS, GRA, PROMETHEE II, VIKOR and consensus ranks are complete permutations of 1..5 per cluster |
| V11 | Monte Carlo has 5000 draws, status COMPLETED, for all 3 clusters |
| V13 | Daily-varying mains formula found at `10_physics_validation.py:362-363` |
| V14 | Demand totals are 100, 150 and 200 L/day, with two equal draws at 07:00 and 19:00 IST |
| V15 | No Rajasthan, Tamil Nadu or Uttarakhand data in the Assam inputs (24 data files scanned) |
| V16 | No CDS credentials in the package (`.cdsapirc` excluded; no API-key pattern found) |
| V18 | The CDS request has 242 requests, all 24 h/day, and the area contains the O1 nearest cells (26.25, 91.5), (27.5, 95.0), (26.75, 90.25) |

## Failed and pending checks

| ID | Status | Detail |
|---|---|---|
| V17 | FAIL (expected) | The existing O1 ERA5 is not continuous. Instant data covers 51,142 of 87,672 hours (58.3%) and accum data 62,101 of 87,672 (70.8%), because only sun-event windows were downloaded. Decision 1 replaces this data, which is used only for O1 traceability. |
| V19 | PENDING | Continuous hourly ERA5 is not downloaded (0/242 files). It requires your approval to run `prepare_era5_hourly_request.py --execute`. |

Scope notes:

- **V12 is INFO only.** It reports which survivor properties are imputed and does not test anything.
- **V15 skips some files on purpose.** It excludes `o2_design_basis_assam.yaml` because that file names the Tamil Nadu grey-box *method* as text. It also excludes the validator's own result files.

## Limitations

1. **ERA5 → site.** Each medoid uses the north-west ERA5 cell of the 0.25° grid, because every medoid lies exactly between grid points. This follows O1's tie-breaking rule. No spatial interpolation is applied.
2. **Mains temperature.** max(5, daily mean T_amb − 6) is an empirical approximation with no Assam measurement behind it.
3. **IST conversion.** O1 floors UTC+05:30 to the hour, which shifts attribution by 30 minutes. O2 keeps the same convention for comparability.
4. **PCM properties.** n-Tricosane (C23) and Paraffin/EG have 10 imputed properties each (MICE-RF-PMM) and RT50 has 4. The database records only a dataset name, `MICE_RF_PMM_Cleaned_Dataset`, as the source, with no primary literature citation. **Missing:** primary references for the C23 and Paraffin/EG values.
5. **O1 basis.** The PCM survivors and physics results come from the O1 basis (100 L/day, 50 kg PCM, Tm window 51–64 °C). They are not valid for 200 L/day without re-screening.
6. **Demand.** Two equal draws and 1 kg/L are assumptions. The 200 L/day baseline is a proposal, not a measured Assam average.
7. **Unused variable.** O1 requested `mean_surface_direct_short_wave_radiation_flux`, but it is absent from every O1 accum file. It is omitted from the O2 request.
8. **Stale O1 narrative.** `final_output_manifest.csv`, `final_project_output_report.txt` and `phase10_preimplementation_audit.txt` contradict the O1 data. Do not cite them.

## Unresolved decisions

1. **Approve the CDS download** (242 requests, about 0.26–0.52 GB, using your CDS account). After it runs, Phase 0 still needs:
   - extraction of the medoid IST-hourly weather and the daily T_mains series
   - a gap check at 87,672 hours per medoid, with no interpolation
   - a rerun of the validator; V19 must pass
2. **Sensitivity draw split.** Confirm the equal split for 100 and 150 L/day (50+50 and 75+75 kg).
3. **Old O2 Assam config.** `objective2-assam/configs/states/assam.yaml` (uncommitted change, 129-point basis) and the `power_RJP_*` files in `objective2-assam/data/objective1/raw_weather/` were left untouched. You decide whether to retire them.
4. **Thesis K=3 justification.** It must be restated: BIC is not minimal at K=3 (section 2 of `PHASE0_CORRECTED_INPUTS.md`).

## Package contents

| File | Status |
|---|---|
| `PHASE0_AUDIT_REPORT.md`, `objective1_frozen/` (31 files), `summary/phase0_file_inventory.csv`, `assam_o2_regime_summary.csv`, `reference_vs_final_medoids.csv`, `build_metadata.json`, `scripts/build_phase0_package.py` | From the previous step, unchanged |
| `o2_design_basis_assam.yaml` | Updated with decisions 1–3 |
| `PHASE0_CORRECTED_INPUTS.md`, `PHASE0_SIGNOFF.md` | New |
| `demand/demand_profile_assam_{100,150,200}Lpd.csv`, `scripts/build_demand_profiles.py` | New |
| `weather/era5_hourly_request_manifest.json`, `scripts/prepare_era5_hourly_request.py` | New (dry run only) |
| `summary/phase0_validation_results.{csv,json}`, `scripts/validate_phase0_package.py` | New |
