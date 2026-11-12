"""
validate_phase0_package.py -- Assam O2 Phase 0 consistency checks (read-only).

Writes summary/phase0_validation_results.csv and .json.
Status values: PASS | FAIL | PENDING (input not yet available) | INFO.
Never interpolates, never modifies Objective 1 or package data files.
"""
import csv, glob, hashlib, json, re, datetime
from pathlib import Path
import numpy as np, pandas as pd

PKG = Path(__file__).resolve().parents[1]
O1 = PKG.parents[2] / "PCM-Selection-ML-model" / "era5-assam"
FZ = PKG / "objective1_frozen"
RES = []
EXPECTED_MEDOIDS = {0: ("ASP_0003", 26.125, 91.625), 1: ("ASP_0036", 27.375, 95.125), 2: ("ASP_0080", 26.625, 90.375)}


def chk(cid, name, ok, detail, status=None):
    RES.append(dict(id=cid, check=name, status=status or ("PASS" if ok else "FAIL"), detail=str(detail)[:400]))


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


# ---- V01-V03 provenance / checksums -------------------------------------------------
inv = pd.read_csv(PKG / "summary/phase0_file_inventory.csv", dtype=str).fillna("")
cp = inv[inv.action == "COPIED"]
bad_pkg = [r.package_path for r in cp.itertuples() if sha(PKG / r.package_path) != r.sha256]
chk("V01", "Frozen copies match inventory SHA-256", not bad_pkg, f"{len(cp)} files; mismatches={bad_pkg}")
bad_src = [r.source_path for r in cp.itertuples() if sha(r.source_path) != r.sha256]
chk("V02", "Objective 1 sources unchanged since freeze", not bad_src, f"{len(cp)} sources; changed={bad_src}")
ref = inv[(inv.action == "REFERENCED_ONLY") & ~inv.sha256.str.startswith("aggregate:")]
bad_ref = [r.source_path for r in ref.itertuples() if sha(r.source_path) != r.sha256]
nc = sorted((O1 / "data/raw/era5/points").glob("era5_AS_points_*.nc"))
agg = hashlib.sha256("".join(f"{p.name}:{sha(p)}" for p in nc).encode()).hexdigest()
agg_inv = inv.loc[inv.sha256.str.startswith("aggregate:"), "sha256"].iloc[0].split(":", 1)[1]
chk("V03", "Referenced large files + 240 ERA5 files unchanged", not bad_ref and agg == agg_inv,
    f"{len(ref)} files changed={bad_ref}; era5 aggregate match={agg == agg_inv}")

# ---- V04-V06 regimes ------------------------------------------------------------------
F = ["GHI_mean", "Ta_mean", "DTR", "RH_mean", "wind_mean"]
a = pd.read_csv(FZ / "clustering/cluster_assignments_assam.csv")
g = pd.read_csv(FZ / "climate/population_grid_points.csv")
s = pd.read_csv(FZ / "climate/climate_signatures_raw.csv")
cnt = a.cluster.value_counts().sort_index().to_dict()
chk("V04", "80 points, K=3, sizes 27/28/25, ids consistent",
    len(a) == 80 and cnt == {0: 27, 1: 28, 2: 25} and set(a.point_id) == set(g.point_id) == set(s.point_id), cnt)
m = a[["point_id", "cluster"]].merge(s[["point_id"] + F], on="point_id")
X = m[F].values; X = (X - X.mean(0)) / X.std(0)
got = {}
for c in range(3):
    i = np.where(m.cluster == c)[0]
    got[c] = m.point_id.iloc[i[np.sqrt(((X[i][:, None] - X[i][None]) ** 2).sum(2)).sum(1).argmin()]]
coords_ok = all(tuple(g.loc[g.point_id == p, ["lat", "lon"]].iloc[0]) == (la, lo) for p, la, lo in EXPECTED_MEDOIDS.values())
ph = pd.read_csv(FZ / "pcm/physics_validation_assam.csv", encoding="utf-8")
chk("V05", "Medoids = ASP_0003/0036/0080 (recomputed, grid coords, physics run)",
    got == {k: v[0] for k, v in EXPECTED_MEDOIDS.items()} and coords_ok
    and ph.groupby("cluster_id").medoid_point_id.first().to_dict() == got, f"recomputed={got}; coords_ok={coords_ok}")
summ = pd.read_csv(PKG / "summary/assam_o2_regime_summary.csv")
chk("V06", "Regime summary agrees with recomputed medoids",
    dict(zip(summ.cluster_id, summ.medoid_id)) == got, dict(zip(summ.regime, summ.medoid_id)))

# ---- V07-V11 PCM chain ----------------------------------------------------------------
db = pd.read_csv(FZ / "pcm/pcm_database_final.csv", encoding="utf-8")
chk("V07", "PCM database: 58 records, unique id and name",
    len(db) == 58 and db.pcm_id.nunique() == 58 and db.product_name.nunique() == 58, f"rows={len(db)}")
fe = pd.read_csv(FZ / "pcm/pcm_feasibility_by_cluster.csv", encoding="utf-8")
fs = pd.read_csv(FZ / "pcm/pcm_feasibility_summary.csv")
el = pd.read_csv(FZ / "pcm/mcdm_cluster_eligibility_summary.csv")
rk = pd.read_csv(FZ / "pcm/mcdm_rankings_by_cluster.csv", encoding="utf-8")
mc = pd.read_csv(FZ / "pcm/monte_carlo_stability_assam.csv", encoding="utf-8")
chk("V08", "Feasibility audit 522 rows = 58 PCM x 3 clusters x 3 relaxation rounds",
    len(fe) == 522 and len(fe) == 58 * 3 * fs.relax_round.nunique(), f"rows={len(fe)}, rounds={sorted(fs.relax_round.unique())}")
sets = {}
for c in range(3):
    sets[c] = dict(mcdm=set(rk[rk.cluster_id == c].product_name), mc=set(mc[mc.cluster_id == c].product_name),
                   phys=set(ph[ph.cluster_id == c].pcm_name))
same = all(len({frozenset(v) for v in d.values()}) == 1 and len(d["mcdm"]) == 5 for d in sets.values())
in_db = set().union(*[d["mcdm"] for d in sets.values()]) <= set(db.product_name)
chk("V09", "5 survivors identical across MCDM, Monte Carlo, physics; all in 58-PCM DB",
    same and in_db and (el.deployable_survivor_count == 5).all() and (el.final_relax_round == 2).all(),
    sorted(sets[0]["mcdm"]))
rcols = ["topsis_rank", "gra_rank", "promethee_rank", "vikor_rank", "consensus_rank"]
perm = all(sorted(rk[rk.cluster_id == c][col]) == [1, 2, 3, 4, 5] for c in range(3) for col in rcols)
chk("V10", "TOPSIS/GRA/PROMETHEE II/VIKOR/Borda-Copeland ranks complete (1..5 per cluster)",
    perm and rk.borda_score.notna().all() and (el.mcdm_ranking_status == "PERFORMED").all(), rcols)
chk("V11", "Monte Carlo: 5000 draws, COMPLETED, all clusters",
    (mc.n_draws == 5000).all() and (mc.status == "COMPLETED").all() and mc.cluster_id.nunique() == 3,
    mc.groupby("cluster_id").n_draws.first().to_dict())
surv = db[db.product_name.isin(sets[0]["mcdm"])]
stat_cols = [c for c in db.columns if c.endswith("_status")]
miss = {r.product_name: [c for c in stat_cols if str(getattr(r, c)) in ("Missing", "nan")] for r in surv.itertuples()}
imp = {r.product_name: [c for c in stat_cols if str(getattr(r, c)) == "Imputed"] for r in surv.itertuples()}
chk("V12", "Survivor property provenance (Missing/Imputed fields reported, none invented)", True,
    f"missing={ {k: v for k, v in miss.items() if v} }; imputed={ {k: v for k, v in imp.items() if v} }", status="INFO")

# ---- V13 mains ------------------------------------------------------------------------
src = (FZ / "provenance/10_physics_validation.py").read_text(encoding="utf-8").splitlines()
mains_ok = ('resample("D").transform("mean")' in src[361]) and ("np.maximum(5.0, daily_ta_mean - 6.0)" in src[362])
chk("V13", "Daily-varying mains formula located (10_physics_validation.py:362-363)", mains_ok, src[362].strip())

# ---- V14 demand -----------------------------------------------------------------------
dem = {}
for t in (100, 150, 200):
    p = PKG / f"demand/demand_profile_assam_{t}Lpd.csv"
    if not p.exists():
        dem[t] = "MISSING"; continue
    d = pd.read_csv(p)
    draws = d[d.draw_volume_L > 0]
    dem[t] = (len(d) == 24 and abs(d.draw_volume_L.sum() - t) < 1e-9 and abs(d.draw_fraction.sum() - 1) < 1e-12
              and draws.hour_ist.tolist() == [7, 19] and draws.draw_mass_kg.tolist() == [t / 2] * 2)
chk("V14", "Demand totals 100/150/200 L/day; two equal draws at 07:00 and 19:00 IST", all(v is True for v in dem.values()), dem)

# ---- V15-V16 contamination / credentials ---------------------------------------------
pat = re.compile(r"RJP_|TNP_|UKP_|rajasthan|tamil", re.I)
data_files = [p for p in PKG.rglob("*") if p.is_file() and p.suffix.lower() in (".csv", ".json", ".yaml", ".nc")
              and "provenance" not in p.parts and "reports" not in p.parts and p.name != "phase0_file_inventory.csv"
              and not p.name.startswith("phase0_validation_results")  # validator's own output
              and p.name != "o2_design_basis_assam.yaml"]  # methodology text cites the TN model by name; not data
hits = [str(p.relative_to(PKG)) for p in data_files if pat.search(p.name)
        or (p.suffix != ".nc" and pat.search(p.read_text(encoding="utf-8", errors="ignore")))]
chk("V15", "No Rajasthan / Tamil Nadu / Uttarakhand data in Assam inputs", not hits, f"{len(data_files)} files scanned; hits={hits}")
uuid = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
cred = [str(p.relative_to(PKG)) for p in PKG.rglob("*") if p.is_file() and (p.name == ".cdsapirc"
        or (p.suffix in (".py", ".txt", ".md", ".json", ".yaml", ".csv") and uuid.search(p.read_text(encoding="utf-8", errors="ignore"))))]
chk("V16", "No CDS credentials in package", not cred, cred)

# ---- V17-V19 weather ------------------------------------------------------------------
import netCDF4 as nc4
full_utc = pd.date_range("2016-01-01 00:00", "2025-12-31 23:00", freq="h")
cov = {}
for kind in ("instant", "accum"):
    t = []
    for f in [p for p in nc if p.name.endswith(f"_{kind}.nc")]:
        with nc4.Dataset(f) as ds:
            t.append(np.asarray(ds.variables["valid_time"][:], dtype="int64"))
    ts = pd.to_datetime(np.unique(np.concatenate(t)), unit="s")
    cov[kind] = dict(present=len(ts), expected=len(full_utc), missing=len(full_utc.difference(ts)),
                     pct=round(100 * len(ts) / len(full_utc), 2))
with nc4.Dataset(nc[0]) as ds:
    lats, lons = ds.variables["latitude"][:], ds.variables["longitude"][:]
cells = {p: (float(lats[np.abs(lats - la).argmin()]), float(lons[np.abs(lons - lo).argmin()])) for p, la, lo in EXPECTED_MEDOIDS.values()}
man = json.loads((PKG / "weather/era5_hourly_request_manifest.json").read_text(encoding="utf-8"))
mcells = {m["point_id"]: (m["o1_cell_lat"], m["o1_cell_lon"]) for m in man["medoids"]}
chk("V17", "Existing O1 ERA5 is continuous hourly 2016-2025", all(v["missing"] == 0 for v in cov.values()), cov)
N, W, S, E = man["area_NWSE"]
in_box = all(S <= la <= N and W <= lo <= E for la, lo in cells.values())
req_ok = (man["n_requests"] == 242 and all(r["request"]["time"] == [f"{h:02d}:00" for h in range(24)] for r in man["requests"]))
chk("V18", "Prepared CDS request: 242 requests, 24 h/day, box contains O1 nearest cells", req_ok and in_box and cells == mcells,
    f"O1 cells={cells}; manifest cells={mcells}; area={man['area_NWSE']}")
raw = sorted((PKG / "weather/raw_era5_hourly").glob("*.nc")) if (PKG / "weather/raw_era5_hourly").exists() else []
chk("V19", "Continuous hourly ERA5 downloaded and gap-free", False,
    f"{len(raw)}/242 files present; download not yet approved/executed", status="PENDING" if len(raw) < 242 else None)

out = PKG / "summary"
pd.DataFrame(RES).to_csv(out / "phase0_validation_results.csv", index=False)
(out / "phase0_validation_results.json").write_text(json.dumps(dict(
    run=datetime.datetime.now().isoformat(timespec="seconds"), results=RES), indent=2), encoding="utf-8")
for r in RES:
    print(f"{r['id']} {r['status']:7s} {r['check']}  | {r['detail'][:230]}")
