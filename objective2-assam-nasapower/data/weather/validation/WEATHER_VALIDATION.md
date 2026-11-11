# Assam NASA POWER weather -- validation

Run: 2026-11-11T19:56:01  
Result: {'PASS': 15, 'INFO': 3}

| ID | Status | Check |
|---|---|---|
| W01 | PASS | 30 raw copies == manifest SHA-256 == unchanged O1 sources |
| W01b | PASS | Phase 0 / O1 inputs + frozen copies unchanged |
| W02 | PASS | Raw metadata: coords == medoid, UTC, API v2.10.2, 5 params, no API messages |
| W03 | PASS | Raw coverage 87,672 h/medoid, no duplicates, no missing hours |
| W04 | PASS | Hourly continuity: 87,648 rows, 1 h steps, 2016-01-01 18:00 -> 2025-12-31 17:00 UTC |
| W05 | PASS | IST labelling: 3,652 days x 24 h; hour_ist=(UTC+6)%24; UTC01->07, UTC13->19 |
| W06 | PASS | Boundary trim: 18 initial + 6 final rows per medoid, logged |
| W07 | PASS | No NaN / -999 / non-OK qc_flag (nothing filled) |
| W08 | PASS | Physical ranges (GHI,GHIcs 0-1400; T -5..45; RH 0-100; wind 0-40) |
| W09 | PASS | Interval-aware night check: GHI <= 5 W/m2 in intervals fully outside sunrise-sunset |
| W10 | INFO | GHI above clear-sky GHI (reported, not failed) |
| W11 | PASS | Interval convention re-test: hour-start centroid within +/-0.25 h of solar noon and best of 3 |
| W12 | INFO | Elevation mismatch POWER cell vs site (reported, not corrected) |
| W13 | PASS | Daily file = same 24 rows (GHI sum, Ta mean, kt = sumGHI/sumGHIcs, zero-denominator flag) |
| W14 | PASS | Mains uses the identical 24-h Ta mean as daily file; formula exact; no incomplete day |
| W15 | PASS | Demand: TN 'hour' schema (IST), totals 100/150/200, draws only at 07 and 19 |
| W16 | INFO | NASA POWER vs O1 ERA5 medoid signature (bias reported, not corrected) |
| W17 | PASS | No Rajasthan / Tamil Nadu / Uttarakhand data in package data |

Details: `weather_validation_results.csv`.