"""
src/weather/inventory.py
=========================
Per point-year weather inventory and cleaned hourly point-year files for the three Assam medoids, 2011-2025, from the
NASA POWER hourly cache (Objective 1 cache family; the 2011-2015 held-out years were downloaded by
../01d_download_nasapower_medoids_2011_2015.py).

Acceptance rule (same as the Rajasthan reference): a point-year is accepted if >= 98 % of its hours are valid
(GHI and T2M present, not the -999 fill) AND no gap exceeds 3 consecutive hours; gaps <= 3 h are linearly interpolated and
flagged (`filled`). Rejected point-years stay in the inventory with their reason; nothing is silently dropped.

Wrong-state protection: the file coordinates must equal the Objective-1 grid coordinates of the medoid and lie inside the
Assam bounding box; the hourly timestamp sequence must be unbroken.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from config import BASE_DIR, O1_REPO_DIR, DATA_DIR, STATE

RAW_DIR = O1_REPO_DIR / "data" / "raw" / "nasapower"
GRID_FILE = O1_REPO_DIR / "data" / "processed" / "population_grid_points.csv"
OUT_DIR = DATA_DIR / "weather" / "point_years" / STATE
INVENTORY_PATH = DATA_DIR / "weather" / "point_years" / "weather_inventory.csv"
MEDOIDS = {0: "ASP_0003", 1: "ASP_0036", 2: "ASP_0080"}
YEARS = range(2011, 2026)
ASSAM_BBOX = {"lat": (24.0, 28.3), "lon": (89.6, 96.1)}
TZ_OFFSET_H = 5.5
MIN_VALID_FRACTION, MAX_FILLABLE_GAP_H = 0.98, 3
RENAME = {"ALLSKY_SFC_SW_DWN": "GHI_Wm2", "CLRSKY_SFC_SW_DWN": "GHI_clearsky_Wm2", "T2M": "T_amb_C",
          "RH2M": "RH_pct", "WS10M": "WS_ms"}


def parse_power_year(pid, year):
    f = RAW_DIR / f"power_{pid}_{year}.json"
    if not f.exists():
        raise FileNotFoundError(f)
    d = json.loads(f.read_text(encoding="utf-8"))
    lon, lat, _ = d["geometry"]["coordinates"]
    par = d["properties"]["parameter"]
    idx = pd.to_datetime(list(par["T2M"].keys()), format="%Y%m%d%H", utc=True)
    df = pd.DataFrame({new: pd.Series(list(par[old].values()), dtype=float) for old, new in RENAME.items()})
    df.insert(0, "timestamp_utc", idx)
    return df.replace(-999.0, np.nan).sort_values("timestamp_utc").reset_index(drop=True), lat, lon


def build_point_years(years=YEARS, verbose=True):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    grid = pd.read_csv(GRID_FILE).set_index("point_id")
    rows = []
    for cid, pid in MEDOIDS.items():
        g = grid.loc[pid]
        for y in years:
            reason = ""
            try:
                df, lat, lon = parse_power_year(pid, y)
            except FileNotFoundError:
                rows.append({"cluster_id": cid, "point_id": pid, "year": y, "accepted": False, "reason": "raw file missing"})
                continue
            if not (abs(lat - g.lat) < 0.01 and abs(lon - g.lon) < 0.01):
                raise SystemExit(f"STOP: {pid} {y} coordinates ({lat},{lon}) differ from the Objective-1 grid ({g.lat},{g.lon})")
            if not (ASSAM_BBOX["lat"][0] <= lat <= ASSAM_BBOX["lat"][1] and ASSAM_BBOX["lon"][0] <= lon <= ASSAM_BBOX["lon"][1]):
                raise SystemExit(f"STOP: {pid} {y} is outside the Assam bounding box")
            expected = pd.date_range(f"{y}-01-01 00:00", f"{y}-12-31 23:00", freq="h", tz="UTC")
            if len(df) != len(expected) or not (df.timestamp_utc.values == expected.values).all():
                raise SystemExit(f"STOP: {pid} {y} hourly sequence is broken ({len(df)} rows)")
            core = df[["GHI_Wm2", "T_amb_C"]].isna().any(axis=1)
            valid = 1.0 - core.mean()
            run = (core != core.shift()).cumsum()
            max_gap = int(core.groupby(run).sum().max()) if core.any() else 0
            ok = valid >= MIN_VALID_FRACTION and max_gap <= MAX_FILLABLE_GAP_H
            rows.append({"cluster_id": cid, "point_id": pid, "year": y, "n_hours": len(df), "valid_fraction": round(valid, 5),
                         "max_gap_h": max_gap, "accepted": bool(ok),
                         "reason": "" if ok else "valid fraction < 98 % or gap > 3 h"})
            if not ok:
                continue
            df["filled"] = core.values
            for c in RENAME.values():
                df[c] = df[c].interpolate(limit=MAX_FILLABLE_GAP_H, limit_direction="both")
            local = df.timestamp_utc + pd.Timedelta(hours=TZ_OFFSET_H)
            df["local_hour"] = local.dt.hour
            df["local_date"] = local.dt.strftime("%Y-%m-%d")
            df["point_id"], df["cluster_id"], df["year"] = pid, cid, y
            df["wind_ms"] = df["WS_ms"]
            df.to_csv(OUT_DIR / f"cluster{cid}_{pid}_{y}.csv", index=False)
    inv = pd.DataFrame(rows)
    inv.to_csv(INVENTORY_PATH, index=False)
    if verbose:
        print(f"point-years: {int(inv.accepted.sum())}/{len(inv)} accepted -> {OUT_DIR}")
    return inv
