"""
build_phase0_package.py  --  Assam Objective 2, Phase 0 input package
=====================================================================
Freezes the authoritative Assam Objective 1 outputs into
phase0_input_package/objective1_frozen/, records SHA-256 provenance for
every file (copied or referenced-only), and derives the regime summary
(medoids, coordinates, climate, mains temperature) directly from the
frozen data -- nothing is hardcoded except the source file list.

Read-only with respect to Objective 1: sources are copied with
shutil.copy2 (timestamps preserved), never modified.

Run:  <python> build_phase0_package.py
"""
import csv, hashlib, json, shutil, datetime
from pathlib import Path

import numpy as np
import pandas as pd

PKG = Path(__file__).resolve().parents[1]
O1 = PKG.parents[2] / "PCM-Selection-ML-model" / "era5-assam"
FROZEN = PKG / "objective1_frozen"
OUT = PKG / "summary"
assert O1.is_dir(), f"Objective 1 repo not found at {O1}"

# (source relative to O1, frozen subfolder, role, status, required_for_O2, purpose)
COPY = [
    ("data/processed/population_grid_points.csv", "climate", "input", "FINAL", "YES", "80 population-weighted ERA5 grid points (id, lat, lon, population, weight, elevation)"),
    ("data/processed/climate_signatures_raw.csv", "climate", "final_output", "FINAL", "YES", "10-yr physical climate signatures per point (incl. Ta_mean, T_mains_est, Tm_target_capped_C)"),
    ("data/processed/climate_signatures_matrix.csv", "climate", "intermediate", "FINAL", "OPTIONAL", "Standardised signature matrix"),
    ("data/processed/pca_loadings.csv", "climate", "final_output", "FINAL", "OPTIONAL", "PCA loadings of signature space"),
    ("data/processed/tm_cap_by_point_assam.csv", "climate", "intermediate", "FINAL", "YES", "Worst-month charging ceiling per point (Tm retargeting input)"),
    ("data/processed/clustering/cluster_assignments_assam.csv", "clustering", "final_output", "FINAL", "YES", "K=3 diag-GMM hard labels + soft membership probabilities"),
    ("data/processed/clustering/cluster_profiles_assam.csv", "clustering", "final_output", "FINAL", "YES", "Per-regime mean climate profile"),
    ("data/processed/clustering/gmm_k_comparison.csv", "clustering", "final_output", "FINAL", "OPTIONAL", "K=2..10 BIC/silhouette/DB/CH grid"),
    ("data/processed/clustering/gmm_bootstrap_stability.csv", "clustering", "final_output", "FINAL", "OPTIONAL", "Bootstrap ARI stability, K=3"),
    ("data/processed/clustering/gmm_model_assam.joblib", "clustering", "final_output", "FINAL", "OPTIONAL", "Fitted GMM (sklearn joblib)"),
    ("data/processed/clustering/scaler_assam.joblib", "clustering", "final_output", "FINAL", "OPTIONAL", "StandardScaler for the 5 GMM features"),
    ("data/processed/design/swh_design_specification.csv", "design", "final_output", "FINAL_O1_SUPERSEDED_FOR_O2", "REFERENCE", "O1 SWH spec (100 L/day, 50 kg PCM) -- superseded by O2 200 L/day spec"),
    ("data/processed/pcm/pcm_database_final.csv", "pcm", "final_output", "FINAL", "YES", "58-record PCM database with per-property provenance status"),
    ("data/processed/feasibility/pcm_feasibility_by_cluster.csv", "pcm", "final_output", "FINAL", "YES", "58 PCMs x 3 clusters x 3 relaxation rounds criterion audit"),
    ("data/processed/feasibility/pcm_feasibility_summary.csv", "pcm", "final_output", "FINAL", "YES", "Feasibility counts per cluster per relaxation round"),
    ("data/processed/pcm/mcdm_cluster_eligibility_summary.csv", "pcm", "final_output", "FINAL", "YES", "MCDM eligibility / status per cluster"),
    ("data/processed/pcm/mcdm_rankings_by_cluster.csv", "pcm", "final_output", "FINAL", "YES", "TOPSIS, GRA, PROMETHEE II, VIKOR, Borda-Copeland consensus ranks (5 survivors x 3)"),
    ("data/processed/pcm/monte_carlo_stability_assam.csv", "pcm", "final_output", "FINAL", "YES", "Monte Carlo rank stability (5000 draws)"),
    ("data/processed/pcm/physics_validation_assam.csv", "pcm", "final_output", "FINAL", "YES", "10-yr physics validation, 5 PCMs x 3 medoids (O1 100 L/day spec)"),
    ("data/preprocessed/climate_signature_report.txt", "reports", "metadata", "FINAL", "REFERENCE", "Phase 2 log"),
    ("data/preprocessed/clustering_report.txt", "reports", "metadata", "FINAL", "REFERENCE", "Phase 3 log (numeric sections current; narrative text partly stale)"),
    ("data/preprocessed/swh_design_report.txt", "reports", "metadata", "FINAL", "REFERENCE", "Phase 4 log"),
    ("data/preprocessed/pcm_database_report.txt", "reports", "metadata", "FINAL", "REFERENCE", "Phase 5 log"),
    ("data/preprocessed/feasibility_filter_report.txt", "reports", "metadata", "FINAL", "REFERENCE", "Phase 6 log"),
    ("data/preprocessed/mcdm_ranking_report.txt", "reports", "metadata", "FINAL", "REFERENCE", "Phase 7 log"),
    ("data/preprocessed/monte_carlo_stability_report.txt", "reports", "metadata", "FINAL", "REFERENCE", "Phase 8 log"),
    ("data/preprocessed/physics_validation_report.txt", "reports", "metadata", "FINAL", "REFERENCE", "Phase 9 log"),
    ("data/preprocessed/qc_report.txt", "reports", "metadata", "FINAL", "REFERENCE", "Preprocessing QC log"),
    ("config.py", "provenance", "metadata", "FINAL", "REFERENCE", "O1 path config (no credentials)"),
    ("01_download_era5_assam.py", "provenance", "metadata", "FINAL", "REFERENCE", "ERA5 request definition (sun-event hour windows)"),
    ("10_physics_validation.py", "provenance", "metadata", "FINAL", "REFERENCE", "Medoid derivation + O1 forcing reconstruction"),
]
# Large / bulk files: hash + reference only, do not copy.
REFERENCE_ONLY = [
    ("data/processed/daily_aggregates_assam.csv", "input", "FINAL", "YES", "Daily aggregates per point, 2016-2025"),
    ("data/processed/climate_assam_points.csv", "intermediate", "FINAL", "OPTIONAL", "Combined sun-event ERA5 table, all points"),
    ("data/preprocessed/assam_cleaned_physical.csv", "intermediate", "FINAL", "OPTIONAL", "Cleaned sun-event table, physical units"),
    ("data/raw/era5/download_status_points.csv", "metadata", "FINAL", "REFERENCE", "ERA5 download log, 240 files"),
    ("data/raw/era5/invariant/era5_ASM_geopotential.nc", "input", "FINAL", "OPTIONAL", "ERA5 geopotential (elevation)"),
]
# Present in O1 but NOT authoritative for the final K=3 pipeline.
SUPERSEDED = [
    ("data/processed/population_grid_points_before_rerun.csv", "129-point grid from before the 2026-10-03 rerun; source of ASP_0012/0092/0028 coordinates"),
    ("data/processed/pcm/pcm_database_assam.csv", "Historical 25-record PCM DB (K=4 era)"),
    ("data/processed/pcm/feasibility_survivors_assam.csv", "Historical K=4 survivors"),
    ("data/processed/pcm/mcdm_full_scores_assam.csv", "Historical K=4 MCDM scores"),
    ("data/processed/pcm/mcdm_topk_assam.csv", "Historical K=4 top-k"),
    ("data/processed/pcm/mcdm_vs_physics_comparison.csv", "K=4 MCDM vs earlier physics run (2026-09-17)"),
    ("data/processed/pcm/physics_validation_results_assam.csv", "Earlier physics run (2026-09-08)"),
    ("data/processed/pcm/physics_validation_spearman_assam.csv", "Earlier physics run (2026-09-08)"),
    ("data/processed/pcm/monte_carlo_stability_assam_stage1.csv", "Stage-1 MC experiment (2026-10-02)"),
    ("data/processed/pcm/recommendation_cards_assam.md", "2026-09-17, predates final rerun"),
    ("data/processed/clustering/kmeans_comparison_assam.csv", "2026-08-11 experiment"),
    ("data/processed/clustering/gmm_cluster_assignments.csv", "Byte-identical duplicate of cluster_assignments_assam.csv"),
    ("data/processed/clustering/gmm_cluster_profiles.csv", "Byte-identical duplicate of cluster_profiles_assam.csv"),
    ("data/processed/clustering/bic_selection_assam.csv", "Duplicate of gmm_k_comparison.csv"),
    ("data/processed/clustering/bootstrap_stability_assam.csv", "Duplicate of gmm_bootstrap_stability.csv"),
    ("data/preprocessed/scalers.pkl", "2026-08-10, predates final rerun"),
    ("final_output_manifest.csv", "Narrative/status columns stale (129 pts, MCDM NOT PERFORMED, MC SKIPPED) -- contradicted by data"),
    ("data/preprocessed/final_project_output_report.txt", "Stale narrative (129 pts, old medoids, MCDM NOT PERFORMED)"),
    ("phase10_preimplementation_audit.txt", "Lists old medoids ASP_0012/0092/0028"),
    ("final_outputs/tables/table07_historical_mcdm_rankings_k4.csv", "Historical K=4 ranking"),
]
EXCLUDED = [(".cdsapirc", "Contains CDS API credentials -- never copy")]


def sha256(p, chunk=1 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def count_rows(p):
    if p.suffix.lower() != ".csv":
        return ""
    with open(p, encoding="utf-8", errors="replace") as f:
        return max(sum(1 for _ in f) - 1, 0)


def mtime(p):
    return datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")


def main():
    FROZEN.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for rel, sub, role, status, req, purpose in COPY:
        src = O1 / rel
        assert src.is_file(), f"missing {src}"
        dst = FROZEN / sub / src.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        h = sha256(src); assert h == sha256(dst), f"hash mismatch after copy: {src}"
        rows.append(dict(source_path=str(src), file_name=src.name, format=src.suffix.lstrip("."), purpose=purpose,
                         rows=count_rows(src), bytes=src.stat().st_size, modified=mtime(src), role=role,
                         status=status, required_for_O2=req, action="COPIED",
                         package_path=str(dst.relative_to(PKG)).replace("\\", "/"), sha256=h))
    for rel, role, status, req, purpose in REFERENCE_ONLY:
        src = O1 / rel
        rows.append(dict(source_path=str(src), file_name=src.name, format=src.suffix.lstrip("."), purpose=purpose,
                         rows=count_rows(src), bytes=src.stat().st_size, modified=mtime(src), role=role,
                         status=status, required_for_O2=req, action="REFERENCED_ONLY", package_path="",
                         sha256=sha256(src)))
    for rel, why in SUPERSEDED:
        src = O1 / rel
        rows.append(dict(source_path=str(src), file_name=src.name, format=src.suffix.lstrip("."), purpose=why,
                         rows=count_rows(src) if src.exists() else "", bytes=src.stat().st_size if src.exists() else "",
                         modified=mtime(src) if src.exists() else "MISSING", role="historical",
                         status="SUPERSEDED_OR_STALE", required_for_O2="NO", action="NOT_COPIED", package_path="",
                         sha256=sha256(src) if src.exists() else ""))
    for rel, why in EXCLUDED:
        rows.append(dict(source_path=str(O1 / rel), file_name=rel, format="", purpose=why, rows="", bytes="",
                         modified="", role="secret", status="EXCLUDED", required_for_O2="NO",
                         action="EXCLUDED", package_path="", sha256=""))
    # ERA5 raw archive: one aggregate row (240 files)
    nc = sorted((O1 / "data/raw/era5/points").glob("era5_AS_points_*.nc"))
    agg = hashlib.sha256("".join(f"{p.name}:{sha256(p)}" for p in nc).encode()).hexdigest()
    rows.append(dict(source_path=str(O1 / "data/raw/era5/points"), file_name="era5_AS_points_YYYY_MM_{instant,accum}.nc (x%d)" % len(nc),
                     format="nc", purpose="Raw ERA5 single-levels, 2016-01..2025-12, sun-event hour windows only (NOT continuous hourly)",
                     rows="", bytes=sum(p.stat().st_size for p in nc), modified=f"{min(map(mtime, nc))} .. {max(map(mtime, nc))}",
                     role="input", status="FINAL_BUT_INCOMPLETE_HOURLY", required_for_O2="DECISION_PENDING",
                     action="REFERENCED_ONLY", package_path="", sha256="aggregate:" + agg))
    pd.DataFrame(rows).to_csv(OUT / "phase0_file_inventory.csv", index=False)

    # ---------- Regime summary derived from frozen data ----------
    F = ["GHI_mean", "Ta_mean", "DTR", "RH_mean", "wind_mean"]
    a = pd.read_csv(FROZEN / "clustering/cluster_assignments_assam.csv")
    s = pd.read_csv(FROZEN / "climate/climate_signatures_raw.csv")
    g = pd.read_csv(FROZEN / "climate/population_grid_points.csv")
    prof = pd.read_csv(FROZEN / "clustering/cluster_profiles_assam.csv")
    m = a[["point_id", "cluster"]].merge(s[["point_id"] + F], on="point_id")
    X = m[F].values; X = (X - X.mean(0)) / X.std(0)  # same as 10_physics_validation.derive_true_medoids
    phys = pd.read_csv(FROZEN / "pcm/physics_validation_assam.csv", encoding="utf-8")
    phys_med = phys.groupby("cluster_id")["medoid_point_id"].first().to_dict()
    summ = []
    for c in sorted(m.cluster.unique()):
        idx = np.where(m.cluster == c)[0]
        d = np.sqrt(((X[idx][:, None] - X[idx][None]) ** 2).sum(2)).sum(1)
        pid = m.point_id.iloc[idx[d.argmin()]]
        assert pid == phys_med[c], f"medoid {pid} != physics run medoid {phys_med[c]}"
        gp = g[g.point_id == pid].iloc[0]; sp = s[s.point_id == pid].iloc[0]; pr = prof[prof.cluster_id == c].iloc[0]
        members = a[a.cluster == c].merge(g, on="point_id")
        summ.append(dict(
            regime=f"C{c}", cluster_id=int(c), medoid_id=pid, medoid_method="min sum Euclidean distance, 5 standardised GMM features",
            lat=gp.lat, lon=gp.lon, elevation_m=round(gp.elevation_m, 1),
            n_points=len(members), population=round(members.population.sum()), population_weight=round(members.weight.sum(), 4),
            medoid_membership_prob=round(float(a.loc[a.point_id == pid, "max_membership_prob"].iloc[0]), 4),
            regime_Ta_mean_C=round(pr.Ta_mean_mean, 2), regime_GHI_mean_Wm2=round(pr.GHI_mean_mean, 1),
            regime_GHI_daily_kWh=round(pr.GHI_daily_kWh_est_mean, 3), regime_RH_mean_pct=round(pr.RH_mean_mean, 1),
            regime_DTR_C=round(pr.DTR_mean, 2), regime_wind_ms=round(pr.wind_mean_mean, 2),
            regime_Tm_target_capped_C=round(pr.Tm_target_capped_C, 2),
            medoid_Ta_mean_C=round(sp.Ta_mean, 2), medoid_GHI_mean_Wm2=round(sp.GHI_mean, 1),
            medoid_RH_mean_pct=round(sp.RH_mean, 1), medoid_wind_ms=round(sp.wind_mean, 2),
            T_mains_regime_mean_C=round(float(np.maximum(5.0, s[s.point_id.isin(members.point_id)].Ta_mean - 6.0).mean()), 2),
            T_mains_medoid_C=round(float(max(5.0, sp.Ta_mean - 6.0)), 2),
            T_mains_formula="max(5, Ta_mean - 6)",
        ))
    sm = pd.DataFrame(summ)
    # cross-check against O1 design spec
    spec_lines = (FROZEN / "design/swh_design_specification.csv").read_text(encoding="utf-8").splitlines()
    hdr = next(i for i, l in enumerate(spec_lines) if l.startswith("Cluster,"))
    import io
    ds = pd.read_csv(io.StringIO("\n".join(l for l in spec_lines[hdr:] if l.strip())))
    for _, r in sm.iterrows():
        v = float(ds.loc[ds.Cluster == r.cluster_id, "T_mains_est_degC"].iloc[0])
        assert abs(v - r.T_mains_regime_mean_C) < 0.01, (r.regime, v, r.T_mains_regime_mean_C)
    sm.to_csv(OUT / "assam_o2_regime_summary.csv", index=False)

    ref = {"C0": ("ASP_0012", 26.375, 92.125, 33, 19.89), "C1": ("ASP_0092", 26.875, 94.875, 61, 19.10),
           "C2": ("ASP_0028", 27.625, 94.875, 35, 16.59)}
    cmp_rows = []
    for _, r in sm.iterrows():
        o = ref[r.regime]
        cmp_rows.append(dict(regime=r.regime, ref_medoid=o[0], final_medoid=r.medoid_id, ref_lat=o[1], final_lat=r.lat,
                             ref_lon=o[2], final_lon=r.lon, ref_n_points=o[3], final_n_points=r.n_points,
                             ref_T_mains=o[4], final_T_mains_regime=r.T_mains_regime_mean_C, final_T_mains_medoid=r.T_mains_medoid_C,
                             match="NO" if (o[0] != r.medoid_id or o[3] != r.n_points) else "YES"))
    pd.DataFrame(cmp_rows).to_csv(OUT / "reference_vs_final_medoids.csv", index=False)

    meta = dict(built=datetime.datetime.now().isoformat(timespec="seconds"), objective1_root=str(O1),
                n_copied=sum(r["action"] == "COPIED" for r in rows), n_referenced=sum(r["action"] == "REFERENCED_ONLY" for r in rows),
                n_superseded=len(SUPERSEDED), era5_nc_files=len(nc), era5_aggregate_sha256=agg)
    (OUT / "build_metadata.json").write_text(json.dumps(meta, indent=2))
    print(sm.T.to_string()); print(pd.DataFrame(cmp_rows).to_string(index=False)); print(meta)


if __name__ == "__main__":
    main()
