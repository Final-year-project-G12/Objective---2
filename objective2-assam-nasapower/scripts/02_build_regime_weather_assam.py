"""02_build_regime_weather_assam.py -- NASA POWER JSON -> TN simulator weather schema.

Reads ONLY data/weather/raw/ (frozen copies). For each medoid:
  * parse 10 yearly JSONs (UTC, -999 -> NaN, NaN kept visible via qc_flag; never filled)
  * rename to TN columns (GHI_Wm2, GHI_clearsky_Wm2, T_amb_C, RH_pct, wind_ms)
  * add IST fields using the empirically supported hour-start convention:
      row HH UTC = [HH, HH+1) UTC = [HH+5:30, HH+6:30) IST; label = IST at interval midpoint
  * trim to complete IST days 2016-01-02 .. 2025-12-31 (drops 18 + 6 rows; logged)
  * daily file from the SAME 24 rows per IST day; kt_daily = sum GHI / sum GHI_clearsky
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
import config as C


def load_medoid(pid):
    frames = []
    for y in C.YEARS:
        j = json.load(open(C.RAW / f"power_{pid}_{y}.json", encoding="utf-8"))
        P = j["properties"]["parameter"]
        missing = [p for p in C.POWER_PARAMS if p not in P]
        if missing:
            raise RuntimeError(f"{pid} {y}: parameters missing {missing}")
        keys = list(P[C.POWER_PARAMS[0]].keys())
        df = pd.DataFrame({p: [P[p].get(k, np.nan) for k in keys] for p in C.POWER_PARAMS},
                          index=pd.to_datetime(keys, format="%Y%m%d%H", utc=True))
        frames.append(df)
    raw = pd.concat(frames)
    raw = raw.apply(pd.to_numeric, errors="coerce").replace(C.FILL_VALUE, np.nan)
    return raw  # duplicates / gaps are NOT fixed here -- validated in script 04


def main():
    C.PROCESSED.mkdir(parents=True, exist_ok=True)
    trim_rows = []
    for cid, (pid, lat, lon) in C.MEDOIDS.items():
        raw = load_medoid(pid)
        df = raw.rename(columns=C.RENAME)
        df.index.name = "timestamp_utc"
        df = df.reset_index()
        start_ist = df.timestamp_utc.dt.tz_convert("Asia/Kolkata")
        mid_ist = start_ist + pd.Timedelta(minutes=30)
        df.insert(1, "interval_start_ist", start_ist.dt.strftime("%Y-%m-%dT%H:%M:%S%z").str.replace(r"(\d\d)(\d\d)$", r"\1:\2", regex=True))
        df.insert(2, "ist_date", mid_ist.dt.strftime("%Y-%m-%d"))
        df.insert(3, "hour_ist", mid_ist.dt.hour.astype(int))
        df["point_id"], df["cluster_id"] = pid, cid
        df["year"] = mid_ist.dt.year.astype(int)
        vals = df[list(C.RENAME.values())]
        df["qc_flag"] = np.where(vals.isna().any(axis=1),
                                 "MISSING:" + vals.isna().apply(lambda r: "|".join(r.index[r]), axis=1), "OK")

        keep = (df.ist_date >= C.FIRST_IST_DATE) & (df.ist_date <= C.LAST_IST_DATE)
        for r in df[~keep].itertuples():
            trim_rows.append(dict(cluster_id=cid, point_id=pid, timestamp_utc=r.timestamp_utc.isoformat(),
                                  ist_date=r.ist_date, hour_ist=r.hour_ist,
                                  reason="incomplete IST day (outside 2016-01-02..2025-12-31)"))
        out = df[keep].reset_index(drop=True)
        out["timestamp_utc"] = out.timestamp_utc.dt.strftime("%Y-%m-%d %H:%M:%S+00:00")
        out.to_csv(C.hourly_file(cid), index=False)

        g = out.groupby("ist_date", sort=True)
        cs = g.GHI_clearsky_Wm2.sum(min_count=1)
        gh = g.GHI_Wm2.sum(min_count=1)
        daily = pd.DataFrame({
            "n_hours": g.size(),
            "GHI_daily_kWh": gh / 1000.0,
            "GHIcs_daily_kWh": cs / 1000.0,
            "kt_daily": np.where(cs > 0, gh / cs.where(cs > 0), np.nan),
            "kt_flag": np.where(cs > 0, "OK", "CLEARSKY_SUM_LE_0"),
            "Ta_mean_C": g.T_amb_C.mean(), "Ta_max_C": g.T_amb_C.max(), "Ta_min_C": g.T_amb_C.min(),
            "RH_mean_pct": g.RH_pct.mean(), "wind_mean_ms": g.wind_ms.mean(),
            "n_missing_values": g.qc_flag.apply(lambda s: int((s != "OK").sum())),
        })
        daily["DTR_C"] = daily.Ta_max_C - daily.Ta_min_C
        # any incomplete / missing day keeps NaN means (pandas skipna would hide gaps):
        bad = (daily.n_hours != 24) | (daily.n_missing_values > 0)
        daily.loc[bad, ["Ta_mean_C", "Ta_max_C", "Ta_min_C", "DTR_C", "RH_mean_pct", "wind_mean_ms",
                        "GHI_daily_kWh", "GHIcs_daily_kWh", "kt_daily"]] = np.nan
        daily["day_complete"] = ~bad
        daily["point_id"], daily["cluster_id"] = pid, cid
        daily.index.name = "ist_date"
        daily.reset_index().to_csv(C.daily_file(cid), index=False)
        print(f"C{cid} {pid}: raw={len(raw)} kept={len(out)} trimmed={int((~keep).sum())} "
              f"days={len(daily)} incomplete_days={int(bad.sum())}")
    pd.DataFrame(trim_rows).to_csv(C.TRIM_LOG, index=False)
    print(f"trim log: {len(trim_rows)} rows -> {C.TRIM_LOG.relative_to(C.ROOT)}")


if __name__ == "__main__":
    main()
