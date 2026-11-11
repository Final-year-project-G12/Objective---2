# Assam Objective 2 — NASA POWER weather inputs

This folder prepares the weather inputs for the Assam Objective 2 simulation, using NASA POWER hourly data at the three Assam climate-regime medoids. It is separate from the existing Objective 2 work. It reuses the NASA POWER files that Objective 1 already downloaded; no new data was downloaded. The tank simulator is not part of this folder yet.

Configuration: `configs/assam_o2_nasapower.yaml`. The Phase 0 design basis is kept, unedited, as `data/inputs/o2_design_basis_assam.yaml`, and it still names ERA5 as the weather source. The new configuration replaces only that weather-source entry.

## Run order

All scripts read their sources without modifying them and write only inside this folder.

```
python scripts/01_freeze_inputs.py              # copy + SHA-256 verify inputs and 30 POWER JSONs
python scripts/02_build_regime_weather_assam.py # hourly + daily regime weather, boundary trim
python scripts/03_build_mains_daily_assam.py    # daily-varying mains temperature
python scripts/04_validate_weather_assam.py     # checks -> data/weather/validation/
```

## How the timestamps are handled

**What each hourly value covers.** The NASA POWER documentation does not say which hour a timestamp refers to. The data shows it is the hour that starts at the timestamp: the value stamped HH UTC is the average over HH:00–(HH+1):00 UTC, which is HH+5:30 to HH+6:30 IST. This is an assumption supported by the data, not a definition NASA has published.

The evidence comes from validation check W11. For each day, the centre of the day's sunlight, weighted by irradiance, was compared with solar noon:

| Reading of the timestamp | Offset from solar noon |
|---|---|
| Hour starting at HH | +0.06 to +0.12 h |
| Instant at HH | about −0.4 h |
| Hour ending at HH | about −0.9 h |

Each offset is a mean over 3,652 days per medoid, with a standard deviation of about 0.32 h. The hour-starting reading fits best. Its remaining 4–7 minute offset is not explained.

**IST labels.** Each row is labelled by the IST time at the middle of its interval: `hour_ist = (UTC hour + 6) mod 24`. The IST date `ist_date` is the date of that middle point.

**Draws.** The 07:00 IST draw falls in the row stamped 01 UTC, covering 06:30–07:30 IST. The 19:00 IST draw falls in the row stamped 13 UTC, covering 18:30–19:30 IST. The demand model spreads each draw evenly over its one-hour interval; nothing is drawn at an exact instant.

**Days at each end.** IST 2016-01-01 cannot be complete, because the files have no data before 2016-01-01 00:00 UTC. IST 2026-01-01 is also incomplete. Both are dropped:

- the first 18 rows (2016-01-01 00:00–17:00 UTC)
- the last 6 rows (2025-12-31 18:00–23:00 UTC)

That leaves 87,648 rows per medoid, covering 3,652 complete IST days from 2016-01-02 to 2025-12-31. Every dropped row is listed in `boundary_trim_log.csv`. Missing values are never interpolated or filled in.

**Daily and mains files.**

- `kt_daily` is the daily clear-sky index: the day's total GHI divided by its total clear-sky GHI. It is not the clearness index relative to extraterrestrial radiation. If the clear-sky total is 0 or less, kt is left blank (NaN) and flagged.
- Mains temperature: `T_mains,d = max(5, mean of the 24 hourly T_amb_C values of IST day d − 6)`. It uses exactly the same 24 rows as the daily file. An incomplete day gets no value and fails validation.

## Outputs (`data/weather/processed/`)

Each file is produced for clusters k = 0, 1, 2, i.e. C0 ASP_0003, C1 ASP_0036, C2 ASP_0080.

- `weather_regime_assam_cluster{k}_hourly.csv`. Columns: `timestamp_utc, interval_start_ist, ist_date, hour_ist, GHI_Wm2, GHI_clearsky_Wm2, T_amb_C, RH_pct, wind_ms, point_id, cluster_id, year, qc_flag`
- `weather_regime_assam_cluster{k}_daily.csv`
- `mains_regime_assam_cluster{k}_daily.csv`
- `boundary_trim_log.csv`

## Not adapted yet: Tamil Nadu simulator

Two parts of the Tamil Nadu simulator still need adapting before it can use these files:

- `tank_model.py:158` works out the draw hour from `timestamp_utc.hour`. It needs to use `hour_ist` instead.
- `run_case.py:62` uses one fixed mains temperature, `T_mains_est_C`. It needs to read the daily mains file instead.
