"""
scripts/g9_assess.py
=======================
G9 assessment (plan WP5 acceptance, WP6 band). Reads the S4/S5/S6 outputs and writes
  results/wp6_band.csv           repeatability band per objective (and per regime)
  results/g9_seed_stability.csv  per-pair hypervolume of each seed's SIMULATED front vs the band
  results/g9_al_summary.csv      active-learning trajectory per pair
  results/g9_grid_check.csv      NSGA-II/AL front vs the dense-grid front (epsilon indicator vs the band)
  results/g9_boundary_check.csv  share of final-front designs sitting at a bound (boundary-artefact detector)

Band definition: the rebuild recipe frozen in docs/REBUILD_COMMON100L.md section 5 (see band_table below): year scatter, time step
(37.5 vs 18.75 s), node count, PCM properties, medoid versus member points, demand and mains.
Objectives are g_window [kWh/yr], g_annual [kWh/yr], d_overheat [h/yr].
"""

import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.optimize.nsga2 import additive_epsilon, hypervolume, non_dominated_mask

OUT = Path("results")
OBJ = ["g_window", "g_annual", "d_overheat"]


def src(name, tag):
    """Use the extended (more AL rounds, warm start) file for a pair when one exists; the original stays on disk."""
    for suf in ("_ext2", "_ext"):
        ext = OUT / f"{name}_{tag}{suf}.csv"
        if ext.exists():
            return ext
    return OUT / f"{name}_{tag}.csv"


def F_of(df):
    return np.column_stack([-df["g_window"], -df["g_annual"], df["d_overheat"]])


def band_table():
    """Rebuild band (recipe frozen in docs/REBUILD_COMMON100L.md section 5): per scope and objective,
    band = sqrt(sd_year^2 + d_dt^2 + d_nodes^2 + d_prop^2 + d_member^2 + d_demand^2 + d_mains^2), each term the RMS over designs of
    the change against its reference variant; sd_year = mean per-year sd / sqrt(2) (selection judges 2-year means)."""
    b = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(OUT / "g9_band_r[0-9].csv")))])
    rows = []
    for scope, g in [("all", b)] + [(f"r{r}", d) for r, d in b.groupby("regime")]:
        for o in OBJ:
            go = g[g.objective == o]
            base = go[go.variant == "base"]
            sd_year = float(base.year_sd.mean() / np.sqrt(2))
            rms = lambda pred: float(np.sqrt((go[pred(go.variant)].delta ** 2).mean())) if pred(go.variant).any() else 0.0  # noqa: E731
            terms = {"sd_year_se": sd_year,
                     "d_dt": rms(lambda v: v == "dt18p75"),
                     "d_nodes": rms(lambda v: v == "nodes20_37p5"),
                     "d_prop": max(rms(lambda v: v.isin(["latent-10", "latent+10"])), rms(lambda v: v.isin(["cond-20", "cond+20"]))),
                     "d_member": rms(lambda v: v.str.startswith("member:")),
                     "d_demand": rms(lambda v: v.isin(["demand0.8", "demand1.2"])),
                     "d_mains": rms(lambda v: v.isin(["mains-2", "mains+2"]))}
            rows.append({"scope": scope, "objective": o, **terms, "band": float(np.sqrt(sum(t ** 2 for t in terms.values()))),
                         "n_designs": int(base.shape[0])})
    t = pd.DataFrame(rows)
    t.to_csv(OUT / "wp6_band.csv", index=False)
    return t


def main():
    band = band_table()
    bv = band[band.scope == "all"].set_index("objective").band.reindex(OBJ).to_numpy()
    print("band (all regimes):", dict(zip(OBJ, bv.round(3))))

    seed_rows, al_rows, bound_rows = [], [], []
    for f in [f for f in sorted(glob.glob(str(OUT / "g9_points_r*_p*.csv"))) if not f.endswith(("_ext.csv", "_ext2.csv"))]:
        tag = Path(f).stem.replace("g9_points_", "")
        pts = pd.read_csv(f)
        ref_row = pd.read_csv(src("g9_ref", tag)).iloc[0]
        ref = np.array([-ref_row.ref_g_window, -ref_row.ref_g_annual, ref_row.ref_d_overheat])
        sf = pd.read_csv(src("g9_seed_front", tag))
        hvs = {}
        for s, g in sf.groupby("seed"):
            ok = g[g.feasible == True]  # noqa: E712
            F = F_of(ok)
            hvs[s] = hypervolume(F[non_dominated_mask(F)], ref) if len(ok) else 0.0
        allok = sf[sf.feasible == True]  # noqa: E712
        Fall = F_of(allok)
        Fm = Fall[non_dominated_mask(Fall)]
        hv_ref = hypervolume(Fm, ref)
        hv_band = abs(hv_ref - hypervolume(Fm + bv, ref))          # hypervolume lost if every objective got worse by the band
        spread = max(hvs.values()) - min(hvs.values())
        seed_rows.append({"pair": tag, **{f"hv_seed{s}": v for s, v in hvs.items()}, "hv_spread": spread,
                          "hv_union": hv_ref, "hv_band": hv_band, "spread_within_band": bool(spread <= hv_band),
                          "feasible_fraction_final": float(sf.feasible.mean())})
        lg = pd.read_csv(src("g9_al_log", tag))
        al_rows.append({"pair": tag, "rounds": int(lg["round"].max()), "n_train_final": int(lg.n_train.max()),
                        "hv_first": float(lg.hv_simulated_front.iloc[0]), "hv_last": float(lg.hv_simulated_front.iloc[-1]),
                        "hv_gain_pct": 100 * (lg.hv_simulated_front.iloc[-1] / lg.hv_simulated_front.iloc[0] - 1),
                        "mean_abs_err_g_annual_first_round": float(lg.mean_abs_err_g_annual.dropna().iloc[0]) if lg.mean_abs_err_g_annual.notna().any() else np.nan,
                        "mean_abs_err_tpcm_first_round": float(lg.mean_abs_err_tpcm.dropna().iloc[0]) if lg.mean_abs_err_tpcm.notna().any() else np.nan})
        # boundary-artefact detector on the final front (feasible, non-dominated among ALL simulated points)
        ok = pts[pts.feasible == True]  # noqa: E712
        front = ok[non_dominated_mask(F_of(ok))]
        for name, mask in {
            "R_in at 10 mm end (<=11 mm)": front.R_in_m <= 0.011, "R_in at 40 mm end (>=39 mm)": front.R_in_m >= 0.039,
            "fraction at 2 % floor (<=2.5 %)": front.fraction <= 0.025, "fraction at 40 % cap (>=39.5 %)": front.fraction >= 0.395}.items():
            bound_rows.append({"pair": tag, "bound": name, "share_of_front": float(mask.mean()), "n_front": len(front)})
    pd.DataFrame(seed_rows).to_csv(OUT / "g9_seed_stability.csv", index=False)
    pd.DataFrame(al_rows).to_csv(OUT / "g9_al_summary.csv", index=False)
    pd.DataFrame(bound_rows).to_csv(OUT / "g9_boundary_check.csv", index=False)

    for gp, gout in (("g9_s6_grid720_", "g9_grid_check.csv"), ("g9_s6_grid_", "g9_grid_check_240.csv")):   # plan R10: the 720-point grid is THE check
        grid_check(gp, gout, F_of, src, bv)
    for name in ("g9_seed_stability", "g9_al_summary", "g9_grid_check", "g9_grid_check_240", "g9_boundary_check"):
        print(chr(10) + " " + name); print(pd.read_csv(OUT / f"{name}.csv").round(3).to_string(index=False))


def grid_check(prefix, out_name, F_of, src, bv):
    grid_rows = []
    for f in sorted(glob.glob(str(OUT / f"{prefix}r*_p1.csv"))):
        tag = Path(f).stem.replace(prefix, "")
        g = pd.read_csv(f)
        gok = g[(g.status == "ok") & (g.feasible == True)]  # noqa: E712
        if len(gok) == 0:
            continue
        Fg_all = F_of(gok)
        Fg = Fg_all[non_dominated_mask(Fg_all)]
        pts = pd.read_csv(src("g9_points", tag))
        pok = pts[pts.feasible == True]  # noqa: E712
        Fp_all = F_of(pok)
        Fp = Fp_all[non_dominated_mask(Fp_all)]
        ref = np.maximum(Fg_all.max(axis=0), Fp_all.max(axis=0))
        ref = ref + 0.05 * (ref - np.minimum(Fg_all.min(axis=0), Fp_all.min(axis=0)))
        eps, worst = additive_epsilon(Fp, Fg)          # does our front cover the grid front?
        grid_rows.append({"pair": tag, "n_grid_ok": len(g[g.status == "ok"]), "n_grid_rejected": int((g.status == "geometry_rejected").sum()),
                          "n_grid_feasible": len(gok), "n_grid_front": len(Fg), "n_final_front": len(Fp),
                          "hv_grid": hypervolume(Fg, ref), "hv_final": hypervolume(Fp, ref),
                          "hv_ratio_final_over_grid": hypervolume(Fp, ref) / hypervolume(Fg, ref),
                          "eps_g_window": -worst[0] if False else worst[0], "eps_g_annual": worst[1], "eps_d_overheat": worst[2],
                          "band_g_window": bv[0], "band_g_annual": bv[1], "band_d_overheat": bv[2],
                          "within_band": bool(np.all(worst <= bv))})
    pd.DataFrame(grid_rows).to_csv(OUT / out_name, index=False)


if __name__ == "__main__":
    main()
