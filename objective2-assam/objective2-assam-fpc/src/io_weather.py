"""Read-only loader + validator for the prepared Assam NASA POWER weather package.

Never writes. Never interpolates or fills. Any violated contract raises WeatherValidationError
listing every problem found.  Demand scheduling must use the `hour_ist` column produced here.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .config_loader import Config

REQUIRED_HOURLY = ["timestamp_utc", "interval_start_ist", "ist_date", "hour_ist", "GHI_Wm2",
                   "GHI_clearsky_Wm2", "T_amb_C", "RH_pct", "wind_ms", "point_id", "cluster_id",
                   "year", "qc_flag"]
REQUIRED_MAINS = ["ist_date", "n_hours", "n_valid_T", "Ta_mean_C", "T_mains_C", "floor_applied",
                  "day_complete", "point_id", "cluster_id"]
NUMERIC_HOURLY = ["GHI_Wm2", "GHI_clearsky_Wm2", "T_amb_C", "RH_pct", "wind_ms"]


class WeatherValidationError(ValueError):
    pass


@dataclass
class RegimeWeather:
    cluster_id: int
    regime: str
    point_id: str
    lat: float
    lon: float
    data: pd.DataFrame            # hourly weather joined with T_mains_C on ist_date
    hourly_path: Path
    mains_path: Path


def fingerprint(path: Path) -> tuple:
    st = Path(path).stat()
    return st.st_size, st.st_mtime_ns


def _contract(cfg: Config) -> dict:
    g = cfg.get
    return dict(rows=g("weather_contract.expected_rows_per_regime"), days=g("weather_contract.expected_ist_days"),
                first=pd.Timestamp(g("weather_contract.first_timestamp_utc")),
                last=pd.Timestamp(g("weather_contract.last_timestamp_utc")),
                ist_off=g("weather_contract.ist_offset_hours_for_label"),
                ghi=g("weather_contract.ghi_range_Wm2"), t=g("weather_contract.t_amb_range_C"),
                rh=g("weather_contract.rh_range_pct"), floor=g("weather_contract.mains_floor_C"),
                offset=g("weather_contract.mains_offset_K"))


def validate_frames(hourly: pd.DataFrame, mains: pd.DataFrame, cfg: Config, cluster_id: int, point_id: str) -> pd.DataFrame:
    """Validate in-memory frames (as read from the files) and return the joined frame.

    Raises WeatherValidationError listing ALL problems. Does not modify its inputs.
    """
    c, bad = _contract(cfg), []
    miss_h = [x for x in REQUIRED_HOURLY if x not in hourly.columns]
    miss_m = [x for x in REQUIRED_MAINS if x not in mains.columns]
    if miss_h: bad.append(f"hourly file missing columns {miss_h}")
    if miss_m: bad.append(f"mains file missing columns {miss_m}")
    if bad:
        raise WeatherValidationError("; ".join(bad))

    h = hourly.copy()
    # ---- row counts / missing values ----
    if len(h) != c["rows"]: bad.append(f"hourly rows {len(h)} != {c['rows']}")
    n_nan = {k: int(h[k].isna().sum()) for k in NUMERIC_HOURLY + ["hour_ist", "ist_date", "timestamp_utc"] if h[k].isna().any()}
    if n_nan: bad.append(f"missing values in hourly file: {n_nan}")
    if (h.qc_flag != "OK").any(): bad.append(f"{int((h.qc_flag != 'OK').sum())} rows with qc_flag != OK")

    # ---- timestamps ----
    ts = pd.to_datetime(h.timestamp_utc, utc=True, errors="coerce")
    if ts.isna().any():
        bad.append(f"{int(ts.isna().sum())} unparseable timestamp_utc values")
    else:
        if ts.duplicated().any(): bad.append(f"{int(ts.duplicated().sum())} duplicate timestamps")
        steps = ts.diff().dropna()
        if not (steps == pd.Timedelta("1h")).all():
            bad.append(f"timestamps not strictly hourly (distinct steps: {sorted({str(s) for s in steps.unique()})[:5]})")
        if ts.iloc[0] != c["first"] or ts.iloc[-1] != c["last"]:
            bad.append(f"time span {ts.iloc[0]} .. {ts.iloc[-1]} != {c['first']} .. {c['last']}")
        # ---- IST labelling: hour_ist = (UTC hour + 6) % 24 ; ist_date = date(UTC + 6 h) ----
        exp_hour = (ts.dt.hour + c["ist_off"]) % 24
        exp_date = (ts + pd.Timedelta(hours=c["ist_off"])).dt.strftime("%Y-%m-%d")
        if not (h.hour_ist.to_numpy() == exp_hour.to_numpy()).all():
            bad.append(f"hour_ist != (UTC hour + {c['ist_off']}) % 24 in {int((h.hour_ist.to_numpy() != exp_hour.to_numpy()).sum())} rows")
        if not (h.ist_date.to_numpy() == exp_date.to_numpy()).all():
            bad.append("ist_date inconsistent with timestamp_utc + 6 h")
    per_day = h.groupby("ist_date").size()
    if len(per_day) != c["days"] or (per_day != 24).any():
        bad.append(f"IST days {len(per_day)} (expected {c['days']}), days with != 24 rows: {int((per_day != 24).sum())}")

    # ---- identity ----
    if (h.point_id != point_id).any(): bad.append(f"point_id differs from {point_id}")
    if (h.cluster_id != cluster_id).any(): bad.append(f"cluster_id differs from {cluster_id}")

    # ---- physical ranges (finite values only; NaNs already reported) ----
    for col, (lo, hi), name in (("GHI_Wm2", c["ghi"], "GHI"), ("GHI_clearsky_Wm2", c["ghi"], "GHI_clearsky"),
                                ("T_amb_C", c["t"], "T_amb"), ("RH_pct", c["rh"], "RH")):
        v = h[col].dropna()
        if ((v < lo) | (v > hi)).any(): bad.append(f"{name} outside [{lo}, {hi}] in {int(((v < lo) | (v > hi)).sum())} rows")
    if (h.wind_ms.dropna() < 0).any(): bad.append("negative wind speed")

    # ---- mains file ----
    m = mains.copy()
    if len(m) != c["days"]: bad.append(f"mains rows {len(m)} != {c['days']}")
    if m.ist_date.duplicated().any(): bad.append("duplicate ist_date in mains file")
    if m[["T_mains_C", "Ta_mean_C"]].isna().any().any(): bad.append("missing T_mains_C / Ta_mean_C values")
    if not m.day_complete.astype(bool).all(): bad.append(f"{int((~m.day_complete.astype(bool)).sum())} incomplete days in mains file")
    if not ((m.n_hours == 24) & (m.n_valid_T == 24)).all(): bad.append("mains days not built from 24 valid hours")
    if (m.point_id != point_id).any() or (m.cluster_id != cluster_id).any(): bad.append("mains point_id/cluster_id mismatch")
    if set(m.ist_date) != set(h.ist_date): bad.append("hourly and mains ist_date sets differ (join would be incomplete)")
    else:
        # T_mains must equal max(floor, mean of the same 24 hourly T_amb - offset)
        exp = np.maximum(c["floor"], h.groupby("ist_date").T_amb_C.mean() - c["offset"])
        got = m.set_index("ist_date").T_mains_C.reindex(exp.index)
        if not np.allclose(got.to_numpy(), exp.to_numpy(), rtol=0, atol=1e-9):
            bad.append(f"T_mains_C differs from max({c['floor']}, 24 h mean T_amb - {c['offset']}); max abs diff "
                       f"{float(np.nanmax(np.abs(got.to_numpy() - exp.to_numpy()))):.3g}")
    if bad:
        raise WeatherValidationError(f"cluster {cluster_id} ({point_id}):\n  " + "\n  ".join(bad))

    out = h.copy()
    out["timestamp_utc"] = ts
    out = out.merge(m[["ist_date", "T_mains_C"]], on="ist_date", how="left", validate="many_to_one")
    if out.T_mains_C.isna().any():
        raise WeatherValidationError("join on ist_date left rows without T_mains_C")
    return out.reset_index(drop=True)


def load_regime_weather(cluster_id: int, cfg: Config) -> RegimeWeather:
    r = cfg.regime(cluster_id)
    hp, mp = cfg.weather_dir / r["hourly_file"], cfg.weather_dir / r["mains_file"]
    for p in (hp, mp):
        if not p.is_file():
            raise FileNotFoundError(f"weather input not found: {p}")
    hourly = pd.read_csv(hp)                      # read-only
    mains = pd.read_csv(mp)
    data = validate_frames(hourly, mains, cfg, cluster_id, r["point_id"])
    return RegimeWeather(cluster_id, r["regime"], r["point_id"], r["lat"], r["lon"], data, hp, mp)


def load_all_regimes(cfg: Config) -> dict:
    return {r["cluster_id"]: load_regime_weather(r["cluster_id"], cfg) for r in cfg.regimes}


def check_upstream_validation(cfg: Config) -> dict:
    """The weather package's own validation results must contain no FAIL."""
    p = cfg.weather_dir / cfg.upstream_validation_file
    if not p.is_file():
        raise FileNotFoundError(f"upstream validation results not found: {p}")
    v = pd.read_csv(p)
    if (v.status == "FAIL").any():
        raise WeatherValidationError(f"upstream weather validation has FAIL checks: {v.loc[v.status == 'FAIL', 'id'].tolist()}")
    return v.status.value_counts().to_dict()
