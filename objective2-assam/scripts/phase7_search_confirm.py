"""
scripts/phase7_search_confirm.py - OBJECTIVE 2, PHASE 7 (Assam): randomised surrogate-ranked search + simulator confirmation.

Single randomised pass (NOT Bayesian optimisation, NOT a GA, NOT NSGA-II):
 1. per (regime, PCM) pair draw random candidates over ALL FOUR variables jointly (d, loading->N, arrangement, flow)
 2. real geometry/constraint gate first (arrangement-specific), keep feasible only
 3. score feasible candidates with the Phase-6 surrogate (primary target: paired gain over the water-only tank, %)
 4. rank across the three arrangements per pair; retain top-K overall + top-M per arrangement
 5. re-run EVERY retained candidate in the real simulator: explore years (for surrogate-vs-simulator error) and SELECT years
    2021-2023 (for selection - the surrogate never saw them)
 6. selection rule applied ONLY on simulator-confirmed select-year results (declared before they were seen, see docs):
      hard   : exact geometry valid; no safety violation; water peak <= 75 C and PCM peak <= 65 C in every select year
      A      : benefit test - mean select-year paired gain must exceed its own across-year standard deviation, else the pair is
               reported as NO MEANINGFUL BENEFIT (best design still shown)
      B      : S0 = candidates within 5 % (relative) of the best select-year gain  [the pre-declared 5 % tolerance is applied to the
               PAIRED GAIN, because applied to total useful energy it would exceed the whole PCM benefit and admit the plain tank]
               tie-breaks: larger temperature-safety margin (within 1 K), then lower pump energy, lower PCM mass, fewer capsules,
               larger void-fraction (constraint) margin
 7. surrogate error > 15 % of the simulator value -> the simulator result is authoritative (logged, never used as final)
Plain tank stays a diagnostic baseline only; it never enters the PCM pool.
Run:  python scripts/phase7_search_confirm.py [--jobs 11] [--n-draw 30000]
"""
import argparse
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from config import RESULTS_DIR
from src.design.constraints import check_design
from src.design.doe import n_from_fraction
from src.design.schema import DesignVector
from src.io_utils import o1_top3, load_system_config, load_design_bounds, config_hashes, get_regime
from src.optimize.evaluate_assam import eval_case_payload, pmap
from src.optimize.features import build_features
from src.weather import roles

OUT = RESULTS_DIR / "phase7"
OUT.mkdir(parents=True, exist_ok=True)
SEED = 20261116
TOL_REL = 0.05
SAFETY_TIE_K = 1.0
WATER_LIM, PCM_LIM = 75.0, 65.0


def draw_candidates(cid, rank, pcm, n_draw, seed):
    sysc, bnd = load_system_config(), load_design_bounds()
    from src.design.geometry import tank_dimensions_m
    v_tank = tank_dimensions_m(sysc)["tank_volume_m3"]
    rng = np.random.default_rng(seed)
    arrs = bnd["capsule_arrangement"]
    rows, seen = [], set()
    d_lo, d_hi = bnd["capsule_diameter_m"]["min"], bnd["capsule_diameter_m"]["max"]
    f_lo, f_hi = bnd["pcm_volume_fraction"]["min"], bnd["pcm_volume_fraction"]["max"]
    m_lo, m_hi = bnd["flow_rate_kg_s"]["min"], bnd["flow_rate_kg_s"]["max"]
    n_rej = 0
    for _ in range(n_draw):
        d = rng.uniform(d_lo, d_hi); f = rng.uniform(f_lo, f_hi); m = rng.uniform(m_lo, m_hi)
        arr = arrs[int(rng.integers(0, len(arrs)))]
        n = n_from_fraction(d, f, v_tank, bnd)
        key = (round(d, 5), n, round(m, 5), arr)
        if key in seen:
            continue
        seen.add(key)
        r = check_design(DesignVector(d, n, m, arr), sysc, bnd)
        if not r["valid"]:
            n_rej += 1
            continue
        rows.append({"cluster_id": cid, "pcm_rank": rank, "pcm": pcm, "arrangement": arr, "d": d, "n": n, "flow": m,
                     "void_fraction": r["void_fraction"], "n_layers": r["n_layers"],
                     "stack_height_m": r["stack_height_m"], "pressure_drop_pa": r["pressure_drop_pa"],
                     "pcm_volume_fraction": r["pcm_volume_fraction"]})
    return pd.DataFrame(rows), n_rej


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=11)
    ap.add_argument("--n-draw", type=int, default=30000)
    ap.add_argument("--top-overall", type=int, default=20)
    ap.add_argument("--top-per-arr", type=int, default=6)
    a = ap.parse_args()
    t0 = time.time()
    sm = joblib.load(RESULTS_DIR / "phase6" / "surrogate_models.joblib")
    reg = sm["regressors"]
    explore = json.loads((RESULTS_DIR / "phase5" / "doe_manifest.json").read_text())["explore_years"]   # same explore subset the surrogate was trained on
    select = roles.years_for("select")

    retained, manifest_pairs = [], []
    for cid, names in sorted(o1_top3("assam").items()):
        for rank, pcm in enumerate(names, start=1):
            cand, n_rej = draw_candidates(cid, rank, pcm, a.n_draw, SEED + 100 * cid + rank)
            X = build_features(cand)
            cand["pred_gain_pct"] = reg["gain_vs_plain_pct"].predict(X)
            cand["pred_useful_kWh"] = reg["useful_energy_kWh"].predict(X)
            cand = cand.sort_values("pred_gain_pct", ascending=False).reset_index(drop=True)
            top = cand.head(a.top_overall)
            per_arr = cand.groupby("arrangement", group_keys=False).head(a.top_per_arr)
            keep = pd.concat([top, per_arr]).drop_duplicates(subset=["d", "n", "flow", "arrangement"]).copy()
            keep["rank_overall"] = keep.index + 1
            keep["case_id"] = [f"s{cid}_p{rank}_{i:03d}" for i in range(len(keep))]
            retained.append(keep)
            manifest_pairs.append({"cluster_id": cid, "pcm_rank": rank, "pcm": pcm, "n_drawn": a.n_draw, "n_feasible": int(len(cand)),
                                   "n_rejected_by_geometry_gate": int(n_rej), "n_retained": int(len(keep)),
                                   "feasible_by_arrangement": cand.arrangement.value_counts().to_dict()})
            print(f"  pair c{cid} p{rank} {pcm}: feasible {len(cand)} / retained {len(keep)}; best surrogate gain {cand.pred_gain_pct.iloc[0]:.2f} %", flush=True)
    R = pd.concat(retained, ignore_index=True)
    R.to_csv(OUT / "surrogate_top_candidates.csv", index=False)
    print(f"retained {len(R)} candidates; simulating on explore ({len(explore)} y) and select ({len(select)} y) years ...", flush=True)

    def payloads(purpose, years):
        return [{"case_id": r.case_id, "cluster_id": int(r.cluster_id), "pcm_rank": int(r.pcm_rank), "pcm": r.pcm,
                 "arrangement": r.arrangement, "d": float(r.d), "n": int(r.n), "flow": float(r.flow), "purpose": purpose,
                 "years": years} for r in R.itertuples()]

    sim_x = pd.DataFrame(pmap(eval_case_payload, payloads("explore", explore), workers=a.jobs))
    print(f"  explore-year confirmation done ({time.time()-t0:.0f}s)", flush=True)
    sim_s = pd.DataFrame(pmap(eval_case_payload, payloads("select", select), workers=a.jobs))
    print(f"  select-year confirmation done ({time.time()-t0:.0f}s)", flush=True)

    keepc = ["case_id", "gain_vs_plain_pct", "useful_energy_kWh", "solar_fraction", "pump_energy_kWh", "pcm_mass_kg", "max_water_temp_C_peak",
             "max_pcm_temp_C_peak", "n_safety_violations_total", "n_shield_water_activations", "n_shield_pcm_activations",
             "useful_energy_kWh_by_year", "mean_f_melt", "complete_melt_cycles", "residual_pct_of_collector"]
    X_ = sim_x[keepc].rename(columns={c: f"explore_{c}" for c in keepc if c != "case_id"})
    S_ = sim_s[keepc].rename(columns={c: f"select_{c}" for c in keepc if c != "case_id"})
    C = R.merge(X_, on="case_id").merge(S_, on="case_id")
    # per-year paired gain on select years -> across-year sd
    from src.optimize.evaluate_assam import plain_baseline
    sd, gmin = [], []
    for r in C.itertuples():
        e = np.array([float(x) for x in r.select_useful_energy_kWh_by_year.split(";")])
        base = np.array([plain_baseline(int(r.cluster_id), y, "select")[0] for y in select])
        g = 100 * (e - base) / base
        sd.append(float(g.std(ddof=1))); gmin.append(float(g.min()))
    C["select_gain_sd_across_years"], C["select_gain_min_year"] = sd, gmin
    # surrogate-vs-simulator error (same explore years the surrogate was trained on) - per candidate
    C["surr_vs_sim_gain_abs_err_pp"] = (C["pred_gain_pct"] - C["explore_gain_vs_plain_pct"]).abs()
    C["surr_vs_sim_useful_rel_err_pct"] = 100 * (C["pred_useful_kWh"] - C["explore_useful_energy_kWh"]).abs() / C["explore_useful_energy_kWh"]
    C["surr_error_over_15pct_flag"] = C["surr_vs_sim_useful_rel_err_pct"] > 15.0
    C["safety_margin_K"] = np.minimum(PCM_LIM - C["select_max_pcm_temp_C_peak"], WATER_LIM - C["select_max_water_temp_C_peak"])
    C["hard_ok"] = (C["select_n_safety_violations_total"] == 0) & (C["select_max_pcm_temp_C_peak"] <= PCM_LIM) & (C["select_max_water_temp_C_peak"] <= WATER_LIM)
    C.to_csv(OUT / "optimized_designs.csv", index=False)

    # selection per pair then per regime
    pair_rows, deploy = [], []
    for (cid, rank), g in C.groupby(["cluster_id", "pcm_rank"]):
        ok = g[g.hard_ok]
        if ok.empty:
            pair_rows.append({"cluster_id": cid, "pcm_rank": rank, "pcm": g.pcm.iloc[0], "status": "NO_HARD_FEASIBLE_CANDIDATE"}); continue
        best = ok.select_gain_vs_plain_pct.max()
        s0 = ok[ok.select_gain_vs_plain_pct >= (1 - TOL_REL) * best] if best > 0 else ok[ok.select_gain_vs_plain_pct >= best]
        s1 = s0[s0.safety_margin_K >= s0.safety_margin_K.max() - SAFETY_TIE_K]
        s1 = s1.assign(_pump=s1.select_pump_energy_kWh.round(6)).sort_values(["_pump", "select_pcm_mass_kg", "n", "void_fraction"],
                                                                         ascending=[True, True, True, False])
        pick = s1.iloc[0]
        benefit = bool(pick.select_gain_vs_plain_pct > pick.select_gain_sd_across_years and pick.select_gain_vs_plain_pct > 0)
        arr_best = ok.groupby("arrangement").select_gain_vs_plain_pct.max()
        pair_rows.append({"cluster_id": cid, "pcm_rank": rank, "pcm": pick.pcm, "case_id": pick.case_id, "arrangement": pick.arrangement,
                          "d_m": pick.d, "n_capsule": int(pick.n), "flow_kg_s": pick.flow, "thickness_m": pick.d / 2,
                          "pcm_volume_fraction_pct": 100 * pick.pcm_volume_fraction, "pcm_mass_kg": pick.select_pcm_mass_kg,
                          "select_gain_pct": pick.select_gain_vs_plain_pct, "select_gain_sd_years_pp": pick.select_gain_sd_across_years,
                          "select_useful_kWh": pick.select_useful_energy_kWh, "select_solar_fraction": pick.select_solar_fraction,
                          "safety_margin_K": pick.safety_margin_K, "best_gain_in_pair_pct": best, "n_in_tolerance_S0": int(len(s0)),
                          "meaningful_benefit": benefit,
                          "arrangement_best_gain_single_layer": arr_best.get("single-layer", np.nan),
                          "arrangement_best_gain_staggered": arr_best.get("staggered", np.nan),
                          "arrangement_best_gain_radial": arr_best.get("radial", np.nan),
                          "arrangement_spread_pp": float(arr_best.max() - arr_best.min()),
                          "arrangement_decisive": bool((arr_best.max() - arr_best.min()) > pick.select_gain_sd_across_years),
                          "status": "SELECTED"})
    P = pd.DataFrame(pair_rows)
    P.to_csv(OUT / "selected_design_per_pair.csv", index=False)
    for cid, g in P[P.status == "SELECTED"].groupby("cluster_id"):
        w = g.sort_values(["select_gain_pct"], ascending=False)
        top = w.iloc[0]
        tied = w[w.select_gain_pct >= (1 - TOL_REL) * top.select_gain_pct]
        t = tied.sort_values(["pcm_rank"]).iloc[0]          # within tolerance: keep the better O1 rank
        deploy.append({**t.to_dict(), "regime_best_gain_pct": float(top.select_gain_pct),
                       "n_pcms_within_tolerance": int(len(tied)), "pcms_within_tolerance": "; ".join(tied.pcm.tolist())})
    D = pd.DataFrame(deploy)
    D.to_csv(OUT / "deployable_design_per_regime.csv", index=False)

    # surrogate vs simulator per arrangement
    sv = C.groupby("arrangement").agg(n=("case_id", "count"), mean_abs_gain_err_pp=("surr_vs_sim_gain_abs_err_pp", "mean"),
                                      max_abs_gain_err_pp=("surr_vs_sim_gain_abs_err_pp", "max"),
                                      mean_useful_rel_err_pct=("surr_vs_sim_useful_rel_err_pct", "mean"),
                                      n_over_15pct=("surr_error_over_15pct_flag", "sum")).reset_index()
    sv.to_csv(OUT / "surrogate_vs_simulator_by_arrangement.csv", index=False)
    man = {"seed": SEED, "n_draw_per_pair": a.n_draw, "top_overall": a.top_overall, "top_per_arrangement": a.top_per_arr,
           "pairs": manifest_pairs, "explore_years": explore, "select_years": select, "tolerance_relative": TOL_REL,
           "safety_tie_K": SAFETY_TIE_K, "n_retained_total": int(len(R)), "wall_seconds": round(time.time() - t0),
           "config_hashes": config_hashes(), "surrogate": sm["best_name"]}
    (OUT / "search_manifest.json").write_text(json.dumps(man, indent=2, default=str), encoding="utf-8")
    print(P[["cluster_id", "pcm", "arrangement", "d_m", "n_capsule", "flow_kg_s", "select_gain_pct", "select_gain_sd_years_pp", "meaningful_benefit"]].round(3).to_string(index=False))
    print(D[["cluster_id", "pcm", "arrangement", "d_m", "n_capsule", "flow_kg_s", "select_gain_pct", "pcms_within_tolerance"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
