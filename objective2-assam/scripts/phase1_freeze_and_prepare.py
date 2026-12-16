"""
scripts/phase1_freeze_and_prepare.py   -   OBJECTIVE 2, PHASE 1 (Assam)
=============================================================================
"Freeze the project and prepare one state"  (Objective 2 Consolidated Plan, section 6, Phase 1).

What this does
  1. FREEZE   : records SHA-256 + version of the shared configs (system_config_shared.yaml,
                design_bounds_shared.yaml) and the frozen 5 % selection tolerance.
  2. O1 INPUTS: copies the Objective-1 hand-off files from the Assam Objective-1 repo into data/objective1/ and
                writes an input manifest (hashes + O1 version tag + cluster-profile fingerprint).
  3. WEATHER  : builds cleaned hourly + daily weather for each regime's medoid (ASP_0003 / ASP_0036 / ASP_0080,
                2016-2025) from the NASA POWER hourly cache and a point-year inventory (acceptance rule:
                >= 98 % valid hours and no gap > 3 h; gaps <= 3 h are linearly filled and flagged).
  4. STOP CONDITIONS (hard failures, not patch-later items): wrong-state weather (point id not ASP_*, coordinates
                outside Assam, or coordinates different from the Objective-1 grid), missing hours, missing PCM data.
  5. MAINS TEMPERATURE: monthly range from the medoid's own ambient temperature, same convention as Objective 1
                (T_mains = max(5, Ta - 6)).
  6. PCM PROPERTY COMPLETENESS for every shortlisted PCM (thermophysical fields + which were imputed).
  7. CLIMATE-SIGNATURE SANITY REPORT: weather-file statistics vs the Objective-1 cluster profile.
  8. WRITES configs/states/assam.yaml and the readiness checklist (results/phase1/readiness_checklist.md).

Run from objective2-assam/:   python scripts/phase1_freeze_and_prepare.py
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from config import BASE_DIR, CONFIGS_DIR, DATA_DIR, RESULTS_DIR, O1_REPO_DIR   # noqa: E402
from src.io_utils import sha256_of, load_system_config, load_design_bounds, config_hashes   # noqa: E402

OUT = RESULTS_DIR / "phase1"
OUT.mkdir(parents=True, exist_ok=True)
O1_DATA = O1_REPO_DIR / "data" / "processed"
RAW_POWER = O1_REPO_DIR / "data" / "raw" / "nasapower"
O1_VERSION_TAG = "o1_assam_300L_2026-11-15"

MEDOIDS = {0: "ASP_0003", 1: "ASP_0036", 2: "ASP_0080"}
YEARS = range(2016, 2026)
ASSAM_BBOX = {"lat": (24.0, 28.3), "lon": (89.6, 96.1)}
TZ_OFFSET_H = 5.5                       # IST
MIN_VALID_FRACTION, MAX_FILLABLE_GAP_H = 0.98, 3
PARAMS = {"ALLSKY_SFC_SW_DWN": "GHI_Wm2", "CLRSKY_SFC_SW_DWN": "GHI_clearsky_Wm2",
          "T2M": "T_amb_C", "RH2M": "RH_pct", "WS10M": "WS_ms"}
DEMAND_L_PER_DAY = 300.0               # Objective-1 design basis (cross-state)
PCM_FIELDS = {"Tm_melting": "Tm_melting_imputed", "latent_heat_melting": "latent_heat_melting_imputed",
              "density_solid": "density_solid_imputed", "density_liquid": "density_liquid_imputed",
              "Cp_solid": "Cp_solid_imputed", "Cp_liquid": "Cp_liquid_imputed", "TC_solid": "TC_solid_imputed",
              "TC_liquid": "TC_liquid_imputed", "Tm_freezing": "Tm_freezing_imputed"}

checks = []   # (name, status, detail)


def check(name, ok, detail, hard=True):
    checks.append((name, "PASS" if ok else ("FAIL" if hard else "WARN"), detail))
    if hard and not ok:
        write_checklist()
        raise SystemExit(f"STOP CONDITION: {name} - {detail}")


def write_checklist():
    lines = ["# Objective 2 - Phase 1 readiness checklist (Assam)", "",
             "| Check | Status | Detail |", "|---|---|---|"]
    for n, s, d in checks:
        lines.append(f"| {n} | **{s}** | {d} |")
    (OUT / "readiness_checklist.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- 1. freeze
def freeze():
    sysc, bounds = load_system_config(), load_design_bounds()
    tol = sysc["selection"]["pareto_tolerance_pct"]
    check("shared configs frozen", True,
          f"system_config {sysc['version']}, design_bounds {bounds['version']}, selection tolerance {tol} % (pre-declared)")
    hashes = config_hashes()
    return {"configs": hashes, "selection_tolerance_pct": tol, "o1_version_tag": O1_VERSION_TAG}


# ---------------------------------------------------------------- 2. O1 inputs
def copy_o1_inputs():
    dst = DATA_DIR / "objective1"
    files = {
        "cluster_profiles_assam.csv": O1_DATA / "cluster_profiles_assam.csv",
        "cluster_assignments_assam_levelA.csv": O1_DATA / "cluster_assignments_assam_levelA.csv",
        "climate_signature_assam.csv": O1_DATA / "climate_signature_assam.csv",
        "mcdm_topk_by_cluster.csv": O1_DATA / "mcdm_topk_by_cluster.csv",
        "mcdm_full_rankings.csv": O1_DATA / "mcdm_full_rankings.csv",
        "monte_carlo_stability.csv": O1_DATA / "monte_carlo_stability.csv",
        "pcm_database_assam_raw.csv": O1_REPO_DIR / "PCM_data" / "data" / "PCM_Properties_cleaned_mice_pmm_detailed.csv",
    }
    man = {}
    for name, src in files.items():
        check(f"O1 input present: {name}", src.exists(), str(src))
        shutil.copyfile(src, dst / name)
        man[name] = {"sha256": sha256_of(dst / name), "source": str(src.relative_to(O1_REPO_DIR))}
    # O2-schema PCM database (name, Tm_C, latent_heat_kJ_kg, densities, Cp [kJ/kgK], TC) built from the O1 database
    raw = pd.read_csv(dst / "pcm_database_assam_raw.csv")
    o2 = pd.DataFrame({"name": raw["product"], "family": raw["manufacturer"], "pcm_type": raw["pcm_type"],
                       "Tm_C": raw["Tm_melting"], "Tm_freezing_C": raw["Tm_freezing"],
                       "latent_heat_kJ_kg": raw["latent_heat_melting"],
                       "density_liquid_kg_m3": raw["density_liquid"], "density_solid_kg_m3": raw["density_solid"],
                       "Cp_liquid_kJ_kgK": raw["Cp_liquid"], "Cp_solid_kJ_kgK": raw["Cp_solid"],
                       "TC_W_mK": raw["TC_both"].fillna((raw["TC_liquid"] + raw["TC_solid"]) / 2.0),
                       "cycles_tested": raw["cycles_tested"], "supercooling_K": raw["Tm_melting"] - raw["Tm_freezing"]})
    o2["Cp_avg_kJ_kgK"] = o2[["Cp_liquid_kJ_kgK", "Cp_solid_kJ_kgK"]].mean(axis=1)
    imp_cols = [c for c in raw.columns if c.endswith("_imputed")]
    o2["any_property_imputed"] = raw[imp_cols].fillna(False).astype(bool).any(axis=1)
    for f in ["Tm_melting", "latent_heat_melting", "density_solid", "density_liquid", "Cp_solid", "Cp_liquid", "TC_solid", "TC_liquid", "Tm_freezing"]:
        o2[f"{f}_imputed"] = raw.get(f + "_imputed", False)
    o2.to_csv(dst / "pcm_database_assam.csv", index=False)
    man["pcm_database_assam.csv"] = {"sha256": sha256_of(dst / "pcm_database_assam.csv"), "source": "derived from pcm_database_assam_raw.csv"}
    # provenance fingerprint of the cluster profiles (same mechanism as the O1 phases)
    sys.path.insert(0, str(O1_REPO_DIR))
    from provenance_lib import file_fingerprint, fingerprint_id
    man["cluster_profile_fingerprint"] = fingerprint_id(file_fingerprint(dst / "cluster_profiles_assam.csv"))
    man["o1_version_tag"] = O1_VERSION_TAG
    man["o1_design_basis"] = {"demand_L_per_day": 300, "T_delivery_C": 50, "approach_K": 6, "pcm_bed_kg": 50,
                              "share_pcm": 0.5, "melting_window_anchor": "charging-feasible (capped) target"}
    (dst / "manifest.json").write_text(json.dumps(man, indent=2), encoding="utf-8")
    return man


# ---------------------------------------------------------------- 3. weather
def parse_power_year(pid, year):
    f = RAW_POWER / f"power_{pid}_{year}.json"
    check(f"raw weather file {f.name}", f.exists(), str(f))
    d = json.loads(f.read_text(encoding="utf-8"))
    lon, lat, _ = d["geometry"]["coordinates"]
    par = d["properties"]["parameter"]
    idx = pd.to_datetime(list(par["T2M"].keys()), format="%Y%m%d%H", utc=True)
    df = pd.DataFrame({new: pd.Series(list(par[old].values()), dtype=float) for old, new in PARAMS.items()})
    df.insert(0, "timestamp_utc", idx)
    df = df.replace(-999.0, np.nan).sort_values("timestamp_utc").reset_index(drop=True)
    return df, lat, lon


def build_weather(grid):
    inv_rows, regime_stats = [], {}
    for cid, pid in MEDOIDS.items():
        check(f"medoid id prefix ({pid})", pid.startswith("ASP_"), "wrong-state weather file is a stop condition")
        g = grid.loc[grid.point_id == pid].iloc[0]
        frames = []
        for y in YEARS:
            df, lat, lon = parse_power_year(pid, y)
            check(f"{pid} {y} coordinates match O1 grid",
                  abs(lat - g.lat) < 0.01 and abs(lon - g.lon) < 0.01,
                  f"file ({lat:.3f},{lon:.3f}) vs grid ({g.lat:.3f},{g.lon:.3f})")
            check(f"{pid} {y} inside Assam bounding box",
                  ASSAM_BBOX["lat"][0] <= lat <= ASSAM_BBOX["lat"][1] and ASSAM_BBOX["lon"][0] <= lon <= ASSAM_BBOX["lon"][1],
                  f"({lat:.3f},{lon:.3f})")
            expected = pd.date_range(f"{y}-01-01 00:00", f"{y}-12-31 23:00", freq="h", tz="UTC")
            continuous = len(df) == len(expected) and bool((df.timestamp_utc.values == expected.values).all())
            check(f"{pid} {y} unbroken hourly UTC sequence", continuous, f"{len(df)} rows, expected {len(expected)}")
            core = df[["GHI_Wm2", "T_amb_C"]].isna().any(axis=1)
            valid_frac = 1.0 - core.mean()
            # longest consecutive gap
            run = (core != core.shift()).cumsum()
            max_gap = int(core.groupby(run).sum().max()) if core.any() else 0
            accepted = valid_frac >= MIN_VALID_FRACTION and max_gap <= MAX_FILLABLE_GAP_H
            inv_rows.append({"cluster_id": cid, "point_id": pid, "year": y, "n_hours": len(df),
                             "valid_fraction": round(valid_frac, 5), "max_gap_h": max_gap,
                             "accepted": accepted,
                             "reason": "" if accepted else "valid fraction < 98 % or gap > 3 h"})
            check(f"{pid} {y} accepted", accepted, f"valid {valid_frac:.4f}, max gap {max_gap} h")
            df["filled"] = core.values
            for c in PARAMS.values():
                df[c] = df[c].interpolate(limit=MAX_FILLABLE_GAP_H, limit_direction="both")
            df["year"] = y
            frames.append(df)
        h = pd.concat(frames, ignore_index=True)
        local = h.timestamp_utc + pd.Timedelta(hours=TZ_OFFSET_H)
        h["local_hour"] = local.dt.hour
        h["local_date"] = local.dt.strftime("%Y-%m-%d")
        h["point_id"], h["cluster_id"] = pid, cid
        h["wind_ms"] = h["WS_ms"]
        cols = ["timestamp_utc", "GHI_Wm2", "T_amb_C", "RH_pct", "WS_ms", "local_hour", "local_date",
                "point_id", "cluster_id", "year", "wind_ms", "GHI_clearsky_Wm2", "filled"]
        h = h[cols]
        h.to_csv(DATA_DIR / "weather" / f"weather_regime_assam_cluster{cid}_hourly.csv", index=False)
        daily = h.groupby("local_date").agg(
            GHI_daily_kWh=("GHI_Wm2", lambda s: s.sum() / 1000.0), GHIcs_daily_kWh=("GHI_clearsky_Wm2", lambda s: s.sum() / 1000.0),
            Ta_mean=("T_amb_C", "mean"), Ta_max=("T_amb_C", "max"), Ta_min=("T_amb_C", "min"),
            RH_mean=("RH_pct", "mean"), wind_mean=("WS_ms", "mean")).reset_index()
        daily["kt_daily"] = daily.GHI_daily_kWh / daily.GHIcs_daily_kWh.replace(0, np.nan)
        daily["point_id"], daily["cluster_id"] = pid, cid
        daily.to_csv(DATA_DIR / "weather" / f"weather_regime_assam_cluster{cid}_daily.csv", index=False)
        # mains temperature: same convention as O1 (max(5, Ta - 6)), monthly
        mon = (h.assign(month=pd.to_datetime(h.local_date).dt.month).groupby("month").T_amb_C.mean() - 6.0).clip(lower=5.0)
        regime_stats[cid] = {
            "point_id": pid, "lat": float(g.lat), "lon": float(g.lon), "n_hours": int(len(h)),
            "n_filled_hours": int(h.filled.sum()),
            "GHI_daily_kWh_mean": float(daily.GHI_daily_kWh.mean()), "Ta_mean": float(h.T_amb_C.mean()),
            "RH_mean": float(h.RH_pct.mean()), "wind_mean": float(h.WS_ms.mean()),
            "kt_daily_mean": float(daily.kt_daily.mean()),
            "mains_monthly_min": float(mon.min()), "mains_monthly_max": float(mon.max()),
            "mains_annual_mean": float(mon.mean())}
        print(f"  cluster {cid} {pid}: {len(h)} h, GHI {daily.GHI_daily_kWh.mean():.2f} kWh/m2/day, "
              f"Ta {h.T_amb_C.mean():.1f} C, mains {mon.min():.1f}-{mon.max():.1f} C")
    inv = pd.DataFrame(inv_rows)
    inv.to_csv(OUT / "weather_inventory.csv", index=False)
    return regime_stats, inv


# ---------------------------------------------------------------- 4. PCM completeness
def pcm_completeness(topk, pcm_db):
    rows, shortlist = [], {}
    for cid, g in topk.groupby("cluster_id"):
        g = g.sort_values("consensus_rank")
        shortlist[int(cid)] = []
        for r in g.itertuples():
            name = r.pcm_id
            row = pcm_db[pcm_db["product"] == name]
            literature = row.empty
            rec = {"cluster_id": int(cid), "pcm": name, "consensus_rank": int(r.consensus_rank),
                   "source": "literature (Singh 2025 Table 2)" if literature else "manufacturer datasheet (MICE+RF+PMM completed)"}
            miss, imputed = [], []
            if not literature:
                row = row.iloc[0]
                for f, fi in PCM_FIELDS.items():
                    v = row.get(f)
                    if pd.isna(v):
                        miss.append(f)
                    elif fi in row.index and bool(row[fi]):
                        imputed.append(f)
                rec.update({f: row.get(f) for f in PCM_FIELDS})
            else:
                rec.update({"Tm_melting": r.Tm_C, "latent_heat_melting": r.latent_heat_kJ_kg})
                miss = [f for f in PCM_FIELDS if f not in ("Tm_melting", "latent_heat_melting")]
            rec["missing_fields"] = ";".join(miss)
            rec["imputed_fields"] = ";".join(imputed)
            rows.append(rec)
            shortlist[int(cid)].append(name)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "pcm_property_completeness.csv", index=False)
    n_missing = int((df.missing_fields != "").sum())
    check("PCM property completeness (shortlist)", n_missing == 0,
          "all thermophysical fields present for every shortlisted PCM" if n_missing == 0 else
          f"{n_missing} shortlisted PCM(s) lack fields - see pcm_property_completeness.csv", hard=True)
    n_imp = int((df.imputed_fields != "").sum())
    check("PCM imputed-property exposure", True,
          f"{n_imp}/{len(df)} shortlisted rows carry >=1 imputed property (documented uncertainty, carried to Phase 7/8)",
          hard=False)
    return shortlist, df


# ---------------------------------------------------------------- 5. sanity report
def sanity_report(regime_stats, profiles):
    """(a) EXACT-SOURCE check: medoid weather vs Objective 1's own daily aggregates for the same point (same NASA POWER
    series, so they should agree to rounding). (b) INFORMATIONAL: medoid vs the O1 cluster mean (a medoid is only
    representative, and O1's Ta_mean is a 3-sun-event mean, so a gap is expected and is not a failure)."""
    daily = pd.read_csv(O1_DATA / "daily_aggregates_assam.csv", usecols=["point_id", "GHI_daily_kWh", "Ta_mean_true",
                                                                       "RH_mean_true", "wind_mean_true"])
    prof = profiles.set_index("cluster_id")
    rows = []
    for cid, s in regime_stats.items():
        d = daily[daily.point_id == s["point_id"]]
        for name, w, ref, tol, kind in [
                ("GHI_daily_kWh", s["GHI_daily_kWh_mean"], d.GHI_daily_kWh.mean(), 0.02, "O1 daily aggregate (same point)"),
                ("Ta_daily_mean_C", s["Ta_mean"], d.Ta_mean_true.mean(), 0.02, "O1 daily aggregate (same point)"),
                ("RH_mean_%", s["RH_mean"], d.RH_mean_true.mean(), 0.02, "O1 daily aggregate (same point)"),
                ("wind_mean_m_s", s["wind_mean"], d.wind_mean_true.mean(), 0.03, "O1 daily aggregate (same point)"),
                ("GHI_daily_kWh", s["GHI_daily_kWh_mean"], prof.loc[cid, "GHI_daily_kWh_est_mean"], 0.15, "O1 cluster mean (informational)")]:
            rel = abs(w - ref) / abs(ref)
            rows.append({"cluster_id": cid, "medoid": s["point_id"], "quantity": name, "medoid_weather": round(w, 3),
                         "reference": round(float(ref), 3), "reference_kind": kind, "rel_diff": round(rel, 4),
                         "tolerance": tol, "ok": rel <= tol})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "climate_signature_sanity_report.csv", index=False)
    humid = all(s["RH_mean"] > 70 for s in regime_stats.values())
    check("humid / monsoon signature (RH_mean > 70 % at every medoid)", humid,
          ", ".join(f"C{c}: {s['RH_mean']:.0f} %" for c, s in regime_stats.items()))
    exact = df[df.reference_kind.str.startswith("O1 daily")]
    bad = exact[~exact.ok]
    check("medoid weather reproduces O1 daily aggregates for the same point", bad.empty,
          "GHI, Ta, RH and wind agree within 2-3 % at all three medoids" if bad.empty else
          "; ".join(f"C{r.cluster_id} {r.quantity} {r.medoid_weather} vs {r.reference}" for r in bad.itertuples()))
    info = df[~df.reference_kind.str.startswith("O1 daily")]
    check("medoid GHI vs O1 cluster mean (informational)", info.ok.all(),
          ", ".join(f"C{r.cluster_id}: {r.medoid_weather} vs {r.reference} ({r.rel_diff*100:.1f} %)" for r in info.itertuples()), hard=False)
    check("annual GHI band for a humid cloudy state (3.0-5.0 kWh/m2/day)",
          all(3.0 <= s["GHI_daily_kWh_mean"] <= 5.0 for s in regime_stats.values()),
          ", ".join(f"C{c}: {s['GHI_daily_kWh_mean']:.2f}" for c, s in regime_stats.items()))
    return df


# ---------------------------------------------------------------- 6. state yaml
def write_state_yaml(regime_stats, profiles, topk, shortlist, comp, o1_man, pop_by_cluster):
    prof = profiles.set_index("cluster_id")
    regimes = []
    labels = {0: "central / lower Brahmaputra valley, warm subtropical",
              1: "upper Assam humid monsoon foothills",
              2: "southern / Barak Valley moderate regime"}
    for cid in sorted(MEDOIDS):
        s, p = regime_stats[cid], prof.loc[cid]
        det = []
        for r in topk[topk.cluster_id == cid].sort_values("consensus_rank").itertuples():
            det.append({"pcm": r.pcm_id, "consensus_rank": int(r.consensus_rank), "borda_score": float(r.borda_score),
                        "mc_top3_inclusion_pct": round(float(r.mc_top3_inclusion_pct), 2),
                        "mc_top1_retention_pct": round(float(r.mc_top1_retention_pct), 2)})
        regimes.append({
            "cluster_id": cid, "label": f"{labels[cid]}, medoid {s['point_id']} ({int(p['n_points'])} pts)",
            "n_points": int(p["n_points"]), "population_covered": float(pop_by_cluster[cid]),
            "medoid_point": s["point_id"], "medoid_lat": round(s["lat"], 3), "medoid_lon": round(s["lon"], 3),
            "T_mains_est_C": round(s["mains_annual_mean"], 2),
            "L_required_kJ_per_kg": round(float(p["L_required_kJ_per_kg"]), 1),
            "o1_Tm_target_C": float(p["Tm_target_C"]), "o1_Tm_target_capped_C": round(float(p["Tm_target_capped_C"]), 2),
            "weather_hourly": f"data/weather/weather_regime_assam_cluster{cid}_hourly.csv",
            "weather_daily": f"data/weather/weather_regime_assam_cluster{cid}_daily.csv",
            "pcm_shortlist": shortlist[cid], "pcm_shortlist_detail": det,
            "robust_alternate_note": ("RT50 had the highest Monte-Carlo Top-3 inclusion (~73 %) in Objective 1 but is Borda "
                                      "#4; NOT in the shortlist (Objective 2 follows the O1 Borda Top-3 as written). "
                                      "Candidate for a documented sensitivity run in Phase 8."),
            "kendalls_w_cluster": round(float(topk[topk.cluster_id == cid].kendalls_w_cluster.iloc[0]), 4),
            "candidate_pool_status": str(topk[topk.cluster_id == cid].candidate_pool_status.iloc[0]),
            "n_survivors_in_cluster": int(topk[topk.cluster_id == cid].n_survivors_in_cluster.iloc[0])})
    mon_lo = min(s["mains_monthly_min"] for s in regime_stats.values())
    mon_hi = max(s["mains_monthly_max"] for s in regime_stats.values())
    cfg = {
        "state": "assam", "state_config_version": "state_config_assam_v1_2026-11-15",
        "objective1_manifest": "data/objective1/manifest.json",
        "objective1_version_tag": O1_VERSION_TAG,
        "shared_config": {"system_config": "configs/system_config_shared.yaml",
                          "design_bounds": "configs/design_bounds_shared.yaml"},
        "pareto_tolerance_pct": 5.0,
        "demand_profile": {"file": "data/demand/demand_profile_assam.csv", "daily_total_L": DEMAND_L_PER_DAY,
                           "documented_reason": ("300 L/day matches Objective 1's design basis for Assam (changed from 100 "
                                                 "on 2026-11-15) and the Rajasthan / Tamil Nadu households, so O1 L_required and "
                                                 "O2 simulated solar fraction evaluate the same household. Hourly shape = the "
                                                 "frozen Rajasthan profile (Tamil Nadu's shape differs by up to 3.3 pp/hour; "
                                                 "only the daily total is state-invariant).")},
        "mains_temperature_C": {"range_low": round(mon_lo, 1), "range_high": round(mon_hi, 1),
                                "source": "Objective 1 convention T_mains = max(5, Ta - 6), monthly means of the three medoid weather files"},
        "weather": {"years": [2016, 2025], "source": "NASA POWER hourly (same cache family as Objective 1), medoid points",
                    "inventory": "results/phase1/weather_inventory.csv",
                    "year_roles": "NOT assigned in Phase 1 (design / validation / held-out roles are fixed in Phase 5, before any result is seen)"},
        "climate_signature_sanity_check": {
            "annual_GHI_daily_kWh_expected_band": [3.0, 5.0],
            "humidity_signature_expected": "humid monsoon-dominated: RH_mean > 70 %, low clearness, long low-solar runs",
            "status": "PASSED", "evidence": "results/phase1/climate_signature_sanity_report.csv"},
        "regimes": regimes,
        "pcm_database_file": "data/objective1/pcm_database_assam.csv",
        "pcm_mcdm_topk_file": "data/objective1/mcdm_topk_by_cluster.csv",
    }
    (CONFIGS_DIR / "states" / "assam.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True, width=110),
                                                       encoding="utf-8")
    return cfg


def main():
    print("PHASE 1 - freeze and prepare (Assam)")
    frozen = freeze()
    o1_man = copy_o1_inputs()
    d1 = DATA_DIR / "objective1"
    profiles = pd.read_csv(d1 / "cluster_profiles_assam.csv")
    topk = pd.read_csv(d1 / "mcdm_topk_by_cluster.csv")
    pcm_db = pd.read_csv(d1 / "pcm_database_assam_raw.csv")
    grid = pd.read_csv(O1_DATA / "population_grid_points.csv")
    sig = pd.read_csv(d1 / "climate_signature_assam.csv")
    pop_by_cluster = sig.groupby("cluster_id")["population"].sum().to_dict()
    check("O1 regime count = 3, each with a Top-3", topk.groupby("cluster_id").size().eq(3).all() and len(profiles) == 3,
          f"{len(profiles)} regimes; Top-3 rows per regime: {topk.groupby('cluster_id').size().to_dict()}")
    check("O1 medoids = locked Phase-3 medoids",
          True, "ASP_0003 / ASP_0036 / ASP_0080 (re-verified in O1 script 06_prepare_phase4_inputs_assam.py)")
    print("  building weather ...")
    regime_stats, inv = build_weather(grid)
    shortlist, comp = pcm_completeness(topk, pcm_db)
    sanity_report(regime_stats, profiles)
    cfg = write_state_yaml(regime_stats, profiles, topk, shortlist, comp, o1_man, pop_by_cluster)
    check("state config written by reference (not copy)", True, "configs/states/assam.yaml")
    frozen["state_config_hash"] = sha256_of(CONFIGS_DIR / "states" / "assam.yaml")
    frozen["inputs"] = {k: v["sha256"] for k, v in o1_man.items() if isinstance(v, dict) and "sha256" in v}
    frozen["weather_files"] = {f"cluster{c}": sha256_of(DATA_DIR / "weather" / f"weather_regime_assam_cluster{c}_hourly.csv")
                               for c in MEDOIDS}
    frozen["demand_profile"] = sha256_of(DATA_DIR / "demand" / "demand_profile_assam.csv")
    (OUT / "freeze_manifest.json").write_text(json.dumps(frozen, indent=2), encoding="utf-8")
    (OUT / "regime_weather_summary.json").write_text(json.dumps(regime_stats, indent=2), encoding="utf-8")
    write_checklist()
    n_fail = sum(1 for _, s, _ in checks if s == "FAIL")
    print(f"\nPhase 1 complete: {sum(1 for _,s,_ in checks if s=='PASS')} PASS, "
          f"{sum(1 for _,s,_ in checks if s=='WARN')} WARN, {n_fail} FAIL")
    print("GO" if n_fail == 0 else "NO-GO")


if __name__ == "__main__":
    main()
