"""04_validate_weather_assam.py -- read-only validation of the Assam NASA POWER weather package.

Writes data/weather/validation/weather_validation_results.csv and WEATHER_VALIDATION.md.
Status: PASS | FAIL | INFO (reported, not a pass/fail criterion). Every row is computed here.
"""
import hashlib, json, re, sys, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
import config as C

R = []
def chk(cid, name, ok, detail, info=False):
    R.append(dict(id=cid, check=name, status="INFO" if info else ("PASS" if ok else "FAIL"), detail=str(detail)[:600]))

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

# ---------------- W01-W03 raw ----------------
rm = pd.read_csv(C.RAW_MANIFEST)
bad = [r.package_path for r in rm.itertuples() if sha(C.ROOT / r.package_path) != r.sha256 or sha(r.source_path) != r.sha256]
chk("W01", "30 raw copies == manifest SHA-256 == unchanged O1 sources", len(rm) == 30 and not bad, f"n={len(rm)} mismatches={bad}")
im = pd.read_csv(C.INPUT_MANIFEST).fillna("")
bad_in = [r.source_path for r in im.itertuples() if sha(r.source_path) != r.source_sha256
          or (r.package_path and sha(C.ROOT / r.package_path) != r.package_sha256)]
chk("W01b", "Phase 0 / O1 inputs + frozen copies unchanged", not bad_in, f"n={len(im)} mismatches={bad_in}")

meta_bad, raw_cov, elev = [], {}, {}
for cid, (pid, lat, lon) in C.MEDOIDS.items():
    keys = []
    for y in C.YEARS:
        j = json.load(open(C.RAW / f"power_{pid}_{y}.json", encoding="utf-8"))
        g = j["geometry"]["coordinates"]; h = j["header"]
        if (abs(g[0] - lon) > 1e-9 or abs(g[1] - lat) > 1e-9 or h["time_standard"] != "UTC"
                or h["api"]["version"] != "v2.10.2" or set(C.POWER_PARAMS) - set(j["properties"]["parameter"])
                or j.get("messages")):
            meta_bad.append(f"{pid}_{y}")
        elev[pid] = g[2]
        keys += list(j["properties"]["parameter"]["T2M"].keys())
    ts = pd.to_datetime(keys, format="%Y%m%d%H", utc=True)
    full = pd.date_range("2016-01-01", "2025-12-31 23:00", freq="h", tz="UTC")
    raw_cov[pid] = dict(n=len(ts), dup=int(ts.duplicated().sum()), missing=len(full.difference(ts)))
chk("W02", "Raw metadata: coords == medoid, UTC, API v2.10.2, 5 params, no API messages", not meta_bad, f"bad={meta_bad}")
chk("W03", "Raw coverage 87,672 h/medoid, no duplicates, no missing hours",
    all(v == dict(n=87672, dup=0, missing=0) for v in raw_cov.values()), raw_cov)

# ---------------- processed hourly ----------------
sun = pd.read_csv(C.SUNTIMES_SRC)
sun = sun[sun.point_id.isin([m[0] for m in C.MEDOIDS.values()])].copy()
sun["t"] = pd.to_datetime(sun.time_utc, utc=True, format="mixed")
sig = pd.read_csv(C.INPUTS / "climate_signatures_raw.csv")
summ = pd.read_csv(C.INPUTS / "assam_o2_regime_summary.csv")
trim = pd.read_csv(C.TRIM_LOG)
per = {k: {} for k in ["W04", "W05", "W06", "W07", "W08", "W09", "W10", "W11", "W12", "W13", "W14", "W16"]}
ok = {k: True for k in per}

for cid, (pid, lat, lon) in C.MEDOIDS.items():
    h = pd.read_csv(C.hourly_file(cid))
    t = pd.to_datetime(h.timestamp_utc, utc=True)
    step = t.diff().dropna().unique()
    o = (len(h) == C.N_ROWS_EXPECTED and len(step) == 1 and step[0] == pd.Timedelta("1h") and t.is_monotonic_increasing
         and not t.duplicated().any() and t.iloc[0] == pd.Timestamp("2016-01-01 18:00", tz="UTC")
         and t.iloc[-1] == pd.Timestamp("2025-12-31 17:00", tz="UTC"))
    per["W04"][pid] = dict(rows=len(h), first=str(t.iloc[0]), last=str(t.iloc[-1]), steps=[str(s) for s in step]); ok["W04"] &= o

    exp_hour = (t.dt.hour + 6) % 24
    exp_date = (t + pd.Timedelta(hours=6)).dt.strftime("%Y-%m-%d")
    ist_start = pd.to_datetime(h.interval_start_ist, utc=True)
    dcount = h.groupby("ist_date").hour_ist.agg(["size", "nunique", "min", "max"])
    o = ((h.hour_ist == exp_hour).all() and (h.ist_date == exp_date).all() and (ist_start == t).all()
         and len(dcount) == C.N_DAYS_EXPECTED and (dcount["size"] == 24).all() and (dcount["nunique"] == 24).all()
         and h.ist_date.min() == C.FIRST_IST_DATE and h.ist_date.max() == C.LAST_IST_DATE
         and set(h.loc[t.dt.hour == 1, "hour_ist"]) == {7} and set(h.loc[t.dt.hour == 13, "hour_ist"]) == {19})
    per["W05"][pid] = dict(days=len(dcount), days_not_24=int((dcount["size"] != 24).sum()), utc01_to_ist=sorted(set(h.loc[t.dt.hour == 1, "hour_ist"])),
                           utc13_to_ist=sorted(set(h.loc[t.dt.hour == 13, "hour_ist"]))); ok["W05"] &= o

    tl = trim[trim.point_id == pid]; tlt = pd.to_datetime(tl.timestamp_utc, utc=True)
    s_ = tlt[tlt < pd.Timestamp("2016-01-02", tz="UTC")]; e_ = tlt[tlt > pd.Timestamp("2025-12-31", tz="UTC")]
    o = (len(tl) == 24 and len(s_) == C.N_TRIM_START and len(e_) == C.N_TRIM_END
         and sorted(s_.dt.hour) == list(range(0, 18)) and sorted(e_.dt.hour) == list(range(18, 24))
         and len(h) + len(tl) == 87672)
    per["W06"][pid] = dict(trimmed=len(tl), start=len(s_), end=len(e_)); ok["W06"] &= o

    cols = list(C.RENAME.values())
    nan = h[cols].isna().sum().to_dict(); fill = int((h[cols] == C.FILL_VALUE).sum().sum())
    o = sum(nan.values()) == 0 and fill == 0 and (h.qc_flag == "OK").all()
    per["W07"][pid] = dict(nan=sum(nan.values()), fill_minus999=fill, qc_not_ok=int((h.qc_flag != "OK").sum())); ok["W07"] &= o

    rng = dict(GHI=(h.GHI_Wm2.min(), h.GHI_Wm2.max()), GHIcs=(h.GHI_clearsky_Wm2.min(), h.GHI_clearsky_Wm2.max()),
               T=(h.T_amb_C.min(), h.T_amb_C.max()), RH=(h.RH_pct.min(), h.RH_pct.max()), wind=(h.wind_ms.min(), h.wind_ms.max()))
    o = (0 <= rng["GHI"][0] and rng["GHI"][1] <= 1400 and 0 <= rng["GHIcs"][0] and rng["GHIcs"][1] <= 1400
         and -5 <= rng["T"][0] and rng["T"][1] <= 45 and 0 <= rng["RH"][0] and rng["RH"][1] <= 100
         and 0 <= rng["wind"][0] and rng["wind"][1] <= 40)
    per["W08"][pid] = {k: (round(a, 2), round(b, 2)) for k, (a, b) in rng.items()}; ok["W08"] &= o

    # interval-aware night check: interval [s, s+1h) entirely outside every daylight window
    sp = sun[sun.point_id == pid]
    win = sp.pivot_table(index="date", columns="event", values="t", aggfunc="first")[["sunrise", "sunset"]]
    win.index = pd.to_datetime(win.index)
    d0 = pd.to_datetime(h.ist_date)
    overlap = np.zeros(len(h), bool)
    for k in (-1, 0, 1):
        w = win.reindex(d0 + pd.Timedelta(days=k))
        sr, ss = w.sunrise.to_numpy(), w.sunset.to_numpy()
        valid = ~pd.isna(sr)
        e = t + pd.Timedelta(hours=1)
        overlap |= valid & (t.to_numpy() < ss) & (e.to_numpy() > sr)
    night = ~overlap
    ng = h.GHI_Wm2[night]
    per["W09"][pid] = dict(night_intervals=int(night.sum()), ghi_gt0=int((ng > 0).sum()), ghi_gt5=int((ng > 5).sum()), max=float(ng.max()))
    ok["W09"] &= int((ng > 5).sum()) == 0

    ex = h.GHI_Wm2 > h.GHI_clearsky_Wm2 + 1e-9
    per["W10"][pid] = dict(hours_GHI_gt_clearsky=int(ex.sum()), pct=round(100 * ex.mean(), 2), max_excess=round(float((h.GHI_Wm2 - h.GHI_clearsky_Wm2).max()), 1))

    noon = sp[sp.event == "noon"].set_index(pd.to_datetime(sp[sp.event == "noon"].date)).t
    hh = h.assign(d=d0, w=h.GHI_Wm2)
    res = {}
    for lab, off in (("hour_start", 0.5), ("instant", 0.0), ("hour_end", -0.5)):
        ep = pd.Timestamp("2016-01-01", tz="UTC")   # unit-safe: Timedelta division, not raw int64
        mid = (t + pd.Timedelta(hours=off) - ep) / pd.Timedelta(hours=1)
        c = (hh.w * mid).groupby(hh.d).sum() / hh.w.groupby(hh.d).sum()
        n = (noon.reindex(c.index) - ep) / pd.Timedelta(hours=1)
        dlt = (c - n).dropna(); res[lab] = (round(dlt.mean(), 3), round(dlt.std(), 3), len(dlt))
    per["W11"][pid] = res; ok["W11"] &= abs(res["hour_start"][0]) <= 0.25 and min(res, key=lambda k: abs(res[k][0])) == "hour_start"

    site = float(summ.loc[summ.medoid_id == pid, "elevation_m"].iloc[0])
    per["W12"][pid] = dict(power_cell_m=elev[pid], site_m=site, diff_m=round(elev[pid] - site, 1),
                           lapse_equiv_K=round(-0.0065 * (elev[pid] - site), 2))

    dd = pd.read_csv(C.daily_file(cid)).set_index("ist_date")
    g = h.groupby("ist_date")
    gh, cs = g.GHI_Wm2.sum(), g.GHI_clearsky_Wm2.sum()
    kt_exp = (gh / cs).where(cs > 0)
    o = (len(dd) == C.N_DAYS_EXPECTED and (dd.n_hours == 24).all() and dd.day_complete.all()
         and np.allclose(dd.GHI_daily_kWh, gh / 1000, rtol=0, atol=1e-9)
         and np.allclose(dd.Ta_mean_C, g.T_amb_C.mean(), rtol=0, atol=1e-9)
         and np.allclose(dd.kt_daily.fillna(-1), kt_exp.fillna(-1), rtol=0, atol=1e-12)
         and ((dd.kt_flag == "OK") == (cs > 0)).all())
    per["W13"][pid] = dict(days=len(dd), incomplete=int((~dd.day_complete).sum()), kt_zero_denominator=int((cs <= 0).sum()),
                           kt_range=(round(dd.kt_daily.min(), 3), round(dd.kt_daily.max(), 3))); ok["W13"] &= o

    mm = pd.read_csv(C.mains_file(cid)).set_index("ist_date")
    exp_m = np.maximum(C.MAINS_FLOOR_C, dd.Ta_mean_C - C.MAINS_OFFSET_K)
    same_idx = mm.index.equals(dd.index)
    dmax = float((mm.Ta_mean_C - dd.Ta_mean_C).abs().max()) if same_idx else np.inf
    o = (same_idx and mm.day_complete.all() and (mm.n_hours == 24).all() and (mm.n_valid_T == 24).all()
         and dmax <= 1e-9 and np.allclose(mm.T_mains_C, exp_m, rtol=0, atol=1e-9) and mm.T_mains_C.notna().all())
    per["W14"][pid] = dict(days=len(mm), incomplete=int((~mm.day_complete).sum()), max_abs_diff_Ta_mean_vs_daily=dmax,
                           T_mains_range=(round(mm.T_mains_C.min(), 2), round(mm.T_mains_C.max(), 2)),
                           floor_days=int(mm.floor_applied.sum())); ok["W14"] &= o

    s0 = sig[sig.point_id == pid].iloc[0]
    per["W16"][pid] = dict(T_mean_power=round(h.T_amb_C.mean(), 2), T_mean_era5_O1=round(s0.Ta_mean, 2),
                           dT=round(h.T_amb_C.mean() - s0.Ta_mean, 2),
                           GHI_daily_power=round(dd.GHI_daily_kWh.mean(), 3), GHI_daily_era5_O1=round(s0.GHI_daily_kWh_est, 3))

names = {"W04": "Hourly continuity: 87,648 rows, 1 h steps, 2016-01-01 18:00 -> 2025-12-31 17:00 UTC",
         "W05": "IST labelling: 3,652 days x 24 h; hour_ist=(UTC+6)%24; UTC01->07, UTC13->19",
         "W06": "Boundary trim: 18 initial + 6 final rows per medoid, logged",
         "W07": "No NaN / -999 / non-OK qc_flag (nothing filled)",
         "W08": "Physical ranges (GHI,GHIcs 0-1400; T -5..45; RH 0-100; wind 0-40)",
         "W09": "Interval-aware night check: GHI <= 5 W/m2 in intervals fully outside sunrise-sunset",
         "W11": "Interval convention re-test: hour-start centroid within +/-0.25 h of solar noon and best of 3",
         "W13": "Daily file = same 24 rows (GHI sum, Ta mean, kt = sumGHI/sumGHIcs, zero-denominator flag)",
         "W14": "Mains uses the identical 24-h Ta mean as daily file; formula exact; no incomplete day"}
for k, n in names.items():
    chk(k, n, ok[k], per[k])
chk("W10", "GHI above clear-sky GHI (reported, not failed)", True, per["W10"], info=True)
chk("W12", "Elevation mismatch POWER cell vs site (reported, not corrected)", True, per["W12"], info=True)
chk("W16", "NASA POWER vs O1 ERA5 medoid signature (bias reported, not corrected)", True, per["W16"], info=True)

# ---------------- W15 demand / W17 isolation ----------------
dem = {}
for tot in (100, 150, 200):
    d = pd.read_csv(C.DEMAND / f"demand_profile_assam_{tot}Lpd.csv")
    dr = d[d.draw_mass_kg > 0]
    dem[tot] = bool(list(d.columns) == ["hour", "draw_fraction", "draw_volume_L", "draw_mass_kg"] and len(d) == 24
                    and abs(d.draw_volume_L.sum() - tot) < 1e-9 and dr.hour.tolist() == list(C.DRAW_HOURS_IST)
                    and dr.draw_mass_kg.tolist() == [tot / 2] * 2)
chk("W15", "Demand: TN 'hour' schema (IST), totals 100/150/200, draws only at 07 and 19", all(dem.values()), dem)
pat = re.compile(r"RJP_|TNP_|UKP_|rajasthan|tamilnadu", re.I)
files = [p for p in (C.ROOT / "data").rglob("*") if p.is_file() and p.suffix in (".csv", ".json")
         and p.parent != C.VALIDATION]
hits = [str(p.relative_to(C.ROOT)) for p in files if pat.search(p.name) or pat.search(p.read_text(encoding="utf-8", errors="ignore"))]
chk("W17", "No Rajasthan / Tamil Nadu / Uttarakhand data in package data", not hits, f"{len(files)} files scanned; hits={hits}")

C.VALIDATION.mkdir(parents=True, exist_ok=True)
df = pd.DataFrame(R).sort_values("id")
df.to_csv(C.VALIDATION / "weather_validation_results.csv", index=False)
cnt = df.status.value_counts().to_dict()
md = [f"# Assam NASA POWER weather -- validation\n", f"Run: {datetime.datetime.now().isoformat(timespec='seconds')}  ",
      f"Result: {cnt}\n", "| ID | Status | Check |", "|---|---|---|"]
md += [f"| {r.id} | {r.status} | {r.check} |" for r in df.itertuples()]
md += ["\nDetails: `weather_validation_results.csv`."]
(C.VALIDATION / "WEATHER_VALIDATION.md").write_text("\n".join(md), encoding="utf-8")
for r in df.itertuples():
    print(f"{r.id:5s} {r.status:5s} {r.check}\n        {r.detail[:330]}")
print(cnt)
sys.exit(1 if cnt.get("FAIL") else 0)
