"""
prepare_era5_hourly_request.py  --  Assam O2 Phase 0, weather Option A
======================================================================
Builds the CDS request set for CONTINUOUS hourly ERA5 (all 24 UTC hours)
2016-2025 around the three final medoids (ASP_0003, ASP_0036, ASP_0080).

Default = DRY RUN: writes weather/era5_hourly_request_manifest.json and
prints the requests. Nothing is sent to CDS.

Mirrors Objective 1's 01_download_era5_assam.py (same dataset, product,
variables actually present in the O1 files, monthly split, separate
instant/accum files, netcdf, unarchived). Changes vs O1:
  * time  : all 24 hours (O1 requested sun-event windows only)
  * area  : grid-aligned box covering the 2x2 ERA5 cells around each medoid
            (O1 used the whole Assam bbox)
  * + one boundary request for 2015-12-31 so IST day 2016-01-01 is complete
  * mean_surface_direct_short_wave_radiation_flux omitted (requested by O1
    but absent from every O1 accum file; not needed by the O2 simulator)

To download (ONLY after explicit approval):
  python prepare_era5_hourly_request.py --execute [--cdsapirc PATH]
Credentials are read at run time by cdsapi (default ~/.cdsapirc, env vars,
or --cdsapirc); they are never copied or logged. Existing files are never
overwritten.
"""
import argparse, csv, json, math, os, sys, datetime
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
WEATHER = PKG / "weather"
RAW_DIR = WEATHER / "raw_era5_hourly"
MANIFEST = WEATHER / "era5_hourly_request_manifest.json"
STATUS = WEATHER / "era5_hourly_download_status.csv"
SUMMARY = PKG / "summary" / "assam_o2_regime_summary.csv"

DATASET = "reanalysis-era5-single-levels"
INSTANT_VARS = ["2m_temperature", "2m_dewpoint_temperature", "10m_u_component_of_wind",
                "10m_v_component_of_wind", "total_cloud_cover", "surface_pressure"]
ACCUM_VARS = ["surface_solar_radiation_downwards", "surface_solar_radiation_downward_clear_sky",
              "surface_thermal_radiation_downwards", "total_precipitation"]
UNITS = {"t2m": "K", "d2m": "K", "u10": "m s-1", "v10": "m s-1", "tcc": "0-1", "sp": "Pa",
         "ssrd": "J m-2 accumulated over the hour ending at valid_time",
         "ssrdc": "J m-2 accumulated over the hour ending at valid_time",
         "strd": "J m-2 accumulated over the hour ending at valid_time",
         "tp": "m accumulated over the hour ending at valid_time"}
HOURS = [f"{h:02d}:00" for h in range(24)]
DAYS = [f"{d:02d}" for d in range(1, 32)]
GRID = 0.25


def o1_cell(lat, lon):
    """Objective 1 nearest-cell rule (10_physics_validation.py: argmin over
    descending lats / ascending lons -> ties go north / west)."""
    clat = math.ceil(lat / GRID) * GRID if (lat / GRID) % 1 == 0.5 else round(lat / GRID) * GRID
    clon = math.floor(lon / GRID) * GRID if (lon / GRID) % 1 == 0.5 else round(lon / GRID) * GRID
    return round(clat, 3), round(clon, 3)


def load_medoids():
    with open(SUMMARY, encoding="utf-8") as f:
        return [dict(regime=r["regime"], point_id=r["medoid_id"], lat=float(r["lat"]), lon=float(r["lon"]))
                for r in csv.DictReader(f)]


def build_requests():
    med = load_medoids()
    for m in med:
        m["o1_cell_lat"], m["o1_cell_lon"] = o1_cell(m["lat"], m["lon"])
    north = max(math.ceil(m["lat"] / GRID) * GRID for m in med)
    south = min(math.floor(m["lat"] / GRID) * GRID for m in med)
    west = min(math.floor(m["lon"] / GRID) * GRID for m in med)
    east = max(math.ceil(m["lon"] / GRID) * GRID for m in med)
    area = [north, west, south, east]
    n_lat, n_lon = round((north - south) / GRID) + 1, round((east - west) / GRID) + 1
    periods = [("2015", "12", ["31"])] + [(str(y), f"{mo:02d}", DAYS) for y in range(2016, 2026) for mo in range(1, 13)]
    reqs = []
    for y, mo, days in periods:
        for vt, vars_ in (("instant", INSTANT_VARS), ("accum", ACCUM_VARS)):
            reqs.append(dict(
                target=f"era5_AS_medoids_hourly_{y}_{mo}_{vt}.nc", var_type=vt,
                request={"product_type": ["reanalysis"], "variable": vars_, "year": [y], "month": [mo],
                         "day": days, "time": HOURS, "area": area, "data_format": "netcdf",
                         "download_format": "unarchived"}))
    n_steps = (datetime.datetime(2026, 1, 1) - datetime.datetime(2015, 12, 31)).days * 24
    est = dict(grid_cells=n_lat * n_lon, grid_shape=[n_lat, n_lon], hourly_steps=n_steps,
               fields_per_full_month_instant=len(INSTANT_VARS) * 744, fields_per_full_month_accum=len(ACCUM_VARS) * 744,
               total_values=n_lat * n_lon * n_steps * (len(INSTANT_VARS) + len(ACCUM_VARS)),
               est_size_MB_range=[round(n_lat * n_lon * n_steps * 10 * b / 1e6) for b in (2, 4)],
               basis="2-4 bytes/value, from O1 files (~2 B/value compressed)")
    return dict(dataset=DATASET, created=datetime.datetime.now().isoformat(timespec="seconds"),
                area_NWSE=area, medoids=med, units=UNITS, n_requests=len(reqs), estimate=est,
                time_selection="all 24 UTC hours; 2015-12-31 (IST boundary) + 2016-01..2025-12",
                requests=reqs)


def execute(spec, cdsapirc):
    import cdsapi  # imported only on execute
    if cdsapirc:
        os.environ["CDSAPI_RC"] = str(cdsapirc)
    c = cdsapi.Client()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    new = not STATUS.exists()
    with open(STATUS, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["timestamp", "target", "status", "bytes", "note"])
        for r in spec["requests"]:
            out = RAW_DIR / r["target"]
            if out.exists():
                w.writerow([datetime.datetime.now().isoformat(), r["target"], "SKIP_EXISTS", out.stat().st_size, ""]); continue
            try:
                c.retrieve(spec["dataset"], r["request"], str(out))
                w.writerow([datetime.datetime.now().isoformat(), r["target"], "OK", out.stat().st_size, ""])
            except Exception as e:  # log and continue; never retry silently into partial files
                if out.exists() and out.stat().st_size < 10_000:
                    out.rename(out.with_suffix(".failed"))
                w.writerow([datetime.datetime.now().isoformat(), r["target"], "FAIL", "", str(e)[:200]])
            f.flush()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--execute", action="store_true", help="actually send CDS requests (requires approval)")
    ap.add_argument("--cdsapirc", type=Path, default=None)
    a = ap.parse_args()
    spec = build_requests()
    WEATHER.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in spec.items() if k != "requests"}, indent=2))
    print("first request:", json.dumps(spec["requests"][0], indent=2))
    print(f"manifest -> {MANIFEST}")
    if a.execute:
        execute(spec, a.cdsapirc)
    else:
        print("DRY RUN: no CDS request sent.")


if __name__ == "__main__":
    sys.exit(main())
