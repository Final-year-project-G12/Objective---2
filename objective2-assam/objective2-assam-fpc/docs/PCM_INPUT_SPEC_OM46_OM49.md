# Assam Objective 2 — PCM Input Specification and Evidence Record: savE® OM46 and savE® OM49

**Date:** 2026-11-11 · **Scope:** documentation only · **Phase 5B readiness: BLOCKED** (section 10)

This record classifies every PCM property for the two primary Objective 1 candidates by the strength of its evidence. It changes no data. The frozen Objective 1 database and the original PCM CSV are read-only sources and are cited, not edited. The machine-readable twin of this record is `configs/pcm_input_evidence_assam.yaml`; if the two ever disagree, the YAML is the file to correct against the sources in section 1.

## 0. Evidence labels used

| Label | Meaning |
|---|---|
| **REPORTED** | An original, non-imputed value in the Objective 1 cleaned dataset (`*_imputed = False`, with an `*_original_text` value). The primary manufacturer datasheet has **not** been seen; see MISSING citations (section 8). |
| **DERIVED** | Computed here or by the Objective 1 builder from REPORTED inputs; the formula is stated (section 4). |
| **IMPUTED** | Statistically filled in the source file (MICE-RF-PMM, `*_imputed = True`, original text "Not reported by manufacturer"). **Not a verified input and not allowed as a simulation input.** |
| **CONDITIONAL** | Reported, but with an unresolved ambiguity or uncertainty; usable only with the stated sensitivity treatment. |
| **MISSING** | No evidence or citation exists. |
| **NOT READY** | Not usable as a simulation input in its current state. |

## 1. Source references

| Item | Location | SHA-256 / note |
|---|---|---|
| Frozen Objective 1 PCM database (Phase 0 copy) | `objective2-assam/phase0_input_package/objective1_frozen/pcm/pcm_database_final.csv` | `0392633f0251b535b0ed2bf3c736c6e516cc1513c0bd38f60b0b37e0bc2bf9c1`; OM46 = line 10 (pcm_id 9), OM49 = line 14 (pcm_id 13) |
| Objective 1 original of that file | `PCM-Selection-ML-model/era5-assam/data/processed/pcm/pcm_database_final.csv` | byte-identical to the Phase 0 copy (same SHA-256), modified 2026-10-04 02:17 |
| Original cleaned PCM source CSV | `PCM-Selection-ML-model/PCM_data/data/PCM_Properties_cleaned_mice_pmm_detailed.csv` | `5d3cd0dedb613d91837aaeb25fe11957681a58f49698511f314c4a06ca8cc0b1`; 55 rows × 59 columns; OM46 = line 9 (row 7), OM49 = line 13 (row 11); modified 2026-09-01 22:48 |
| Database builder (read only, **not run**) | `PCM-Selection-ML-model/era5-assam/06_build_pcm_database_final.py` | Source path: line 31. Imputation counting: lines 44–48 (`IMPUTABLE_PROPS`) and 183–186. `TC_status`: line 149 (checks only `TC_liquid_imputed` / `TC_solid_imputed`). Thermal-conductivity average: line 136. Supercooling: lines 161–166. ρ_H: lines 247–250. Cp_avg: line 264. Sorting and renumbering of `pcm_id`: lines 280–281. File modified 2026-10-29, after the database (2026-10-04), so the exact script version that produced the database is unproven; an independent recomputation of `n_properties_imputed` over all 55 source rows matches the frozen database exactly. |
| Manufacturer datasheets (Pluss Advanced Technologies) | — | **MISSING** for both PCMs. The database records only `manufacturer = Pluss Advanced Technologies` and `data_source_detail = MICE_RF_PMM_Cleaned_Dataset`. |

`pcm_id` 9 and 13 are positions after the builder sorts by Tm; they are not source-row numbers.

## 2. Property tables

Units: Tm, T_freezing in °C; L in kJ/kg; ρ in kg/m³; Cp in kJ/(kg·K); k in W/(m·K). "Sim input" = may be used as a simulation input.

### 2.1 savE® OM46 (frozen database id 9)

| Property | Value | Label | Sim input | Source field / original text |
|---|---:|---|---|---|
| Melting temperature Tm | 47.0 | REPORTED | yes | `Tm_melting`, original "47" |
| Freezing temperature | 45.0 | REPORTED | yes | `Tm_freezing`, original "45" |
| Latent heat of melting L | 177 | REPORTED | yes | `latent_heat_melting`, original "177.0" |
| Density, liquid | 880 | REPORTED | yes | `density_liquid`, original "880.0" |
| Density, solid | 917 | REPORTED | yes | `density_solid`, original "917.0" |
| Cp, liquid | 2.7 | REPORTED | yes | `Cp_liquid`, original "2.7" |
| Cp, solid | 2.5 | REPORTED | yes | `Cp_solid`, original "2.5" |
| Cp average | 2.6 | DERIVED | yes | (2.7 + 2.5)/2; `Cp_avg_is_derived = True` |
| k, liquid | 0.1 | REPORTED | yes | `TC_liquid`, original "0.1" |
| k, solid | 0.2 | REPORTED | yes | `TC_solid`, original "0.2" |
| k average (`TC_W_mK`) | 0.15 | DERIVED | yes (see 4.2) | (0.1 + 0.2)/2 |
| Cycles tested | 2000 | REPORTED (approximate) | yes | `cycles_tested`, original "~2000" (a tilde: approximate), status "Reported by manufacturer" |
| Supercooling | 2.0 K | DERIVED | yes | Tm − T_freezing = 47.0 − 45.0; DB status column says "Reported", the `is_derived` flag says True |
| Volumetric latent energy ρ_H | 162.309 MJ/m³ | DERIVED | yes | ρ_solid × L / 1000 |
| Flammability | No | REPORTED | yes | `flammability`, `flammability_imputed = False` |
| **Volume expansion** | 13.1 % | **IMPUTED — NOT READY** | **no** | `volume_expansion`, original "Not reported by manufacturer" |
| k, "both phases" (`TC_both`) | 0.35 | IMPUTED (unused) | no | `TC_both`, original "Not reported by manufacturer" |
| Heat storage | 48 Wh/kg | IMPUTED | no | `heat_storage_Wh_kg` |
| Flash point | 206 °C | IMPUTED | no | `flash_point` |
| Latent heat of freezing | 182 kJ/kg | REPORTED (source only, not in database) | not needed | `latent_heat_freezing` |
| Nucleation temperature | 45.0 °C | REPORTED (source only, not in database) | not needed | `Tm_nucleation`, original "45.0" |
| Maximum operating temperature | 90 °C | REPORTED (source only, not in database) | not needed | `max_op_temp` |

### 2.2 savE® OM49 (frozen database id 13)

| Property | Value | Label | Sim input | Source field / original text |
|---|---:|---|---|---|
| Melting temperature Tm | 49.0 | REPORTED | yes | `Tm_melting`, original "49" |
| Freezing temperature | 45.5 | **CONDITIONAL** (midpoint of two reported values) | with sensitivity | `Tm_freezing`, original text "48 and 43" (section 6) |
| Latent heat of melting L | 224 | REPORTED | yes | `latent_heat_melting`, original "224.0" |
| Density, liquid | 780 | REPORTED | yes | `density_liquid`, original "780.0" |
| Density, solid | 816 | REPORTED | yes | `density_solid`, original "816.0" |
| Cp, liquid | 2.4 | REPORTED | yes | `Cp_liquid`, original "2.4" |
| Cp, solid | 2.1 | REPORTED | yes | `Cp_solid`, original "2.1" |
| Cp average | 2.25 | DERIVED | yes | (2.4 + 2.1)/2 |
| k, liquid | 0.27 | REPORTED | yes | `TC_liquid`, original "0.27" |
| k, solid | 0.33 | REPORTED | yes | `TC_solid`, original "0.33" |
| k average (`TC_W_mK`) | 0.30 | DERIVED | yes (see 4.2) | (0.27 + 0.33)/2 |
| Cycles tested | 1200 | REPORTED | yes | `cycles_tested`, original "1200", status "Reported by manufacturer" |
| Supercooling | 3.5 K (range 1–6 K) | **CONDITIONAL** | with sensitivity | Tm − midpoint = 49.0 − 45.5 (section 6) |
| Volumetric latent energy ρ_H | 182.784 MJ/m³ | DERIVED | yes | ρ_solid × L / 1000 |
| Flammability | No | REPORTED | yes | `flammability`, `flammability_imputed = False` |
| **Volume expansion** | 12.5 % | **IMPUTED — NOT READY** | **no** | `volume_expansion`, original "Not reported by manufacturer" |
| k, "both phases" (`TC_both`) | 0.208 | IMPUTED (unused) | no | `TC_both`, original "Not reported by manufacturer" |
| Nucleation temperature | 45.5 °C | IMPUTED | no | `Tm_nucleation`; numerically equal to the freezing midpoint, so it gives no independent corroboration |
| Heat storage | 64 Wh/kg | IMPUTED | no | `heat_storage_Wh_kg` |
| Flash point | 170 °C | IMPUTED | no | `flash_point` |
| Latent heat of freezing | 230 kJ/kg | REPORTED (source only, not in database) | not needed | `latent_heat_freezing` |
| Maximum operating temperature | 100 °C | REPORTED (source only, not in database) | not needed | `max_op_temp` |

## 3. Evidence classification summary

| | OM46 | OM49 |
|---|---|---|
| REPORTED, simulation-eligible | Tm, T_freezing, L, ρ (liq, sol), Cp (liq, sol), k (liq, sol), cycles (approximate), flammability | Tm, L, ρ (liq, sol), Cp (liq, sol), k (liq, sol), cycles, flammability |
| DERIVED, simulation-eligible | Cp_avg, k average, supercooling, ρ_H | Cp_avg, k average, ρ_H |
| CONDITIONAL | cycles ("~2000", approximate) | freezing temperature, supercooling |
| IMPUTED (not eligible) | volume expansion, `TC_both`, heat storage, flash point | volume expansion, `TC_both`, nucleation temperature, heat storage, flash point |
| MISSING | primary datasheet citation; measurement conditions | primary datasheet citation; measurement conditions |

The source file records no measurement temperatures for ρ, Cp or k, so the conditions of every reported thermophysical value are unknown.

## 4. Derived-property calculations

All inputs are REPORTED values from section 2.

### 4.1 Calculations

| Quantity | Formula | OM46 | OM49 |
|---|---|---|---|
| Cp_avg | (Cp_liquid + Cp_solid)/2 | (2.7 + 2.5)/2 = **2.6** | (2.4 + 2.1)/2 = **2.25** |
| k average | (k_liquid + k_solid)/2 | (0.1 + 0.2)/2 = **0.15** | (0.27 + 0.33)/2 = **0.30** |
| Supercooling | Tm − T_freezing | 47.0 − 45.0 = **2.0 K** | 49.0 − 45.5 = **3.5 K** |
| ρ_H | ρ_solid × L / 1000 | 917 × 177 / 1000 = **162.309 MJ/m³** | 816 × 224 / 1000 = **182.784 MJ/m³** |
| OM49 freezing temperature | mean of the two reported observations | — | (48 + 43)/2 = **45.5** |

The builder takes the **solid** density when it is present (line 247). With the liquid density, ρ_H would be 880 × 177 / 1000 = 155.760 (OM46) and 780 × 224 / 1000 = 174.720 (OM49), about 4–5 % lower. Which density applies is a modelling choice for Phase 5B.

### 4.2 Remarks

- **k average** is a simple arithmetic mean of the two phases (builder line 136). The database also carries `TC_liquid_W_mK` and `TC_solid_W_mK`, so a phase-dependent conductivity can be used instead.
- **Supercooling** is `max(0, round(Tm − T_freezing, 2))` (builder lines 161–166). The database status column reads "Reported" although the value is derived; the `supercooling_is_derived = True` flag is the correct indicator.

## 5. Imputation annotation (supplements the database fields; does not replace them)

The database fields for both PCMs are **kept exactly as generated**: `n_properties_imputed = 1` and `any_property_imputed = True`. Read them together with this annotation:

- **The only counted flag is `TC_both_imputed`.** The builder counts the flags in `IMPUTABLE_PROPS` (lines 44–48 and 183–186). For both PCMs, `TC_both_imputed` is the only one of those flags set.
- **`TC_both` is an unused fallback conductivity field.** The builder uses it only when liquid and solid conductivity are missing (lines 136–138), which is not the case here. It is not a column in the frozen database. The imputed values (0.35 and 0.208 W/m·K) also differ strongly from the reported liquid/solid means (0.15 and 0.30), so they are not usable as corroboration.
- **The liquid and solid conductivities used in the simulation are reported values.** `TC_liquid_imputed` and `TC_solid_imputed` are both `False` for both PCMs, so `TC_status = Reported` (line 149) is correct for the values actually used.
- **Classification:** a metadata-mapping inconsistency. The count is correct at the level of the source record but misleading at the level of the frozen database. It is neither an imputed simulation input nor a derived property. Seven of the 55 detailed source records share this pattern (a nonzero count with `TC_both_imputed` as the only counted flag, and no "Imputed" status in any database status column).
- **The three `*_is_derived = True` flags are not imputation flags.** They mark supercooling, ρ_H and Cp_avg as computed from reported inputs.
- **Other source flags that are imputed but never counted** (they are not in `IMPUTABLE_PROPS`): volume expansion, heat storage and flash point (both PCMs), and nucleation temperature (OM49 only). Volume expansion is the one that matters for Phase 5B (section 7).

## 6. OM49 supercooling uncertainty

| Quantity | Value | Basis |
|---|---:|---|
| Melting temperature | 49 °C | Reported |
| Freezing observations | 43 °C and 48 °C | Source `Tm_freezing_original_text` = "48 and 43" |
| Baseline freezing temperature | 45.5 °C | Midpoint of the two observations (`Tm_freezing_imputed = False`) |
| **Baseline supercooling** | **3.5 K** | 49 − 45.5 |
| Lower bound | 1 K | 49 − 48 |
| Upper bound | 6 K | 49 − 43 |

The source gives the two numbers without saying what they represent (for example two measurements or two conditions), so the midpoint is a convention, not a measured value, and the label is CONDITIONAL.

**For future sensitivity analysis:** wherever supercooling or the freezing temperature enters a Phase 5B calculation, run three cases for OM49: 1 K (freezing at 48 °C), 3.5 K (baseline) and 6 K (freezing at 43 °C). No other values are proposed. OM46 has a single freezing value (45 °C, supercooling 2.0 K) and no range is recorded.

## 7. Volume expansion — NOT READY

| PCM | Recorded value | Label |
|---|---:|---|
| OM46 | 13.1 % | IMPUTED, original text "Not reported by manufacturer" |
| OM49 | 12.5 % | IMPUTED, original text "Not reported by manufacturer" |

- The source column carries no unit field; the percentage reading comes from the audit instructions.
- These values are **not verified** and must **not** be used as simulation inputs. No replacement value is proposed.
- **Consistency check, not an input:** the reported densities give an apparent solid-to-liquid change of about 4.2 % (917/880 − 1) for OM46 and 4.6 % (816/780 − 1) for OM49, roughly a third of the imputed values. The temperatures of the density measurements are not recorded, so this does not establish the true expansion. It does show that the imputed values cannot be taken at face value.
- **Where verified data is needed:** (a) the manufacturer's technical data sheet for each product (Pluss Advanced Technologies), stating volumetric expansion or density change on melting; or (b) a peer-reviewed measurement for these specific products, with its citation and test temperatures. Neither is in hand.
- **What it blocks:** capsule fill fraction, headspace and any geometry check that depends on the PCM volume change (section 10).

## 8. Manufacturer datasheets — MISSING

| PCM | Primary datasheet citation | Status |
|---|---|---|
| savE® OM46 | none recorded | **MISSING** |
| savE® OM49 | none recorded | **MISSING** |

When located, record for each property: document title, version and date, URL or file hash, and the page or table. Until then, REPORTED means "original value in the cleaned Objective 1 dataset", not "verified against the datasheet".

## 9. Missing-input register

| ID | PCM | Item | Status | Needed evidence | Blocks Phase 5B? |
|---|---|---|---|---|---|
| M1 | OM46 | Volume expansion | NOT READY (imputed 13.1 %) | Verified datasheet or literature value with test temperatures | **Yes**, for capsule fill / headspace / geometry checks |
| M2 | OM49 | Volume expansion | NOT READY (imputed 12.5 %) | Same | **Yes**, same scope |
| M3 | OM46 | Primary datasheet citation | MISSING | Datasheet reference per section 8 | Yes, for any claim of manufacturer-verified inputs; provisional use needs your approval |
| M4 | OM49 | Primary datasheet citation | MISSING | Same | Same |
| M5 | OM49 | Meaning of freezing observations 43 °C and 48 °C | CONDITIONAL | Datasheet or literature explanation; otherwise run the 1 / 3.5 / 6 K sensitivity cases | No, if the sensitivity cases are run |
| M6 | Both | Measurement conditions (temperatures) of ρ, Cp and k | MISSING context | Datasheet or literature | No (documented limitation) |
| M7 | OM46 | Cycle count "~2000" is approximate | CONDITIONAL | Datasheet figure | No |
| M8 | Both | Imputed `TC_both`, heat storage, flash point (and OM49 nucleation temperature) | IMPUTED, not used | None while unused. Flash point would need a sourced value before any safety use. | No |

## 10. Phase 5B readiness

| Gate | Requirement | Status |
|---|---|---|
| G1 | Thermophysical inputs for the enthalpy model: Tm, L, ρ, Cp, k | Available as REPORTED/DERIVED values from the cleaned dataset; **not datasheet-verified** |
| G2 | Volume expansion verified | **NOT MET** (M1, M2) |
| G3 | Primary datasheet citations | **NOT MET** (M3, M4) |
| G4 | OM49 supercooling range planned | Documented in section 6; to be run as a sensitivity study |
| G5 | Imputed values excluded from simulation inputs | Met by this specification (section 2, "Sim input" column) |

**Overall: BLOCKED.** G2 and G3 are not met. The block lifts if either:
1. verified volume-expansion values and datasheet citations are supplied; or
2. you explicitly approve a **provisional-evidence mode** that uses only the REPORTED and DERIVED values above, excludes volume expansion, avoids any capsule-fill or headspace check, and labels all results "inputs not datasheet-verified".

Phase 5B has not been started.

## 11. What this record changed

Nothing in the data. New files only: this document and `configs/pcm_input_evidence_assam.yaml`, plus a short pointer added to the project `README.md`. The frozen database and the source CSV keep the SHA-256 values in section 1.
