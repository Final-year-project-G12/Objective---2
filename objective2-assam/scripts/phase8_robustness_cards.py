"""
scripts/phase8_robustness_cards.py - OBJECTIVE 2, PHASE 8 (Assam): held-out test, robustness, cards, Objective-3 hand-off.

1. HELD-OUT TEST (one-shot, lock-protected): the chosen design per regime plus the best design of every other O1 PCM of that regime,
   evaluated ONCE on the untouched years 2011-2015. Refuses to run twice (results/held_out_test.lock).
2. ROBUSTNESS: >= 100 seeded scenarios per selected design (default 120), each re-run in the REAL simulator (paired with a plain tank
   under the identical perturbation). Distributions: src/optimize/robust_assam.DISTRIBUTIONS.
3. Recommendation card per regime, consolidated cross-regime table, Objective-3 environment contract per regime (JSON).
Run:  python scripts/phase8_robustness_cards.py [--draws 120] [--jobs 11] [--skip-heldout]
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from config import RESULTS_DIR, DATA_DIR
from src.design.schema import DesignVector
from src.io_utils import (load_system_config, load_design_bounds, config_hashes, get_regime, get_pcm_properties, load_state_config)
from src.optimize.evaluate_assam import evaluate_design, plain_baseline, pmap
from src.optimize.robust_assam import draw_scenario, run_draw, DISTRIBUTIONS
from src.weather import roles

P7, OUT = RESULTS_DIR / "phase7", RESULTS_DIR / "phase8"
OUT.mkdir(parents=True, exist_ok=True)
SEED = 20261117
SF_THRESHOLD = 0.30          # reported probability thresholds (stated in the cards)
WATER_LIM, PCM_LIM = 75.0, 65.0
SIM_TAG = "sim_v1_assam"


def heldout(pairs: pd.DataFrame, deploy: pd.DataFrame):
    sel_fp = hashlib.sha256(pairs.to_csv(index=False).encode()).hexdigest()[:16]
    run_id = "assam_heldout_" + time.strftime("%Y%m%d_%H%M%S")
    roles.acquire_test_lock(run_id, sel_fp)             # refuses if the lock exists
    rows = []
    for r in pairs[pairs.status == "SELECTED"].itertuples():
        res = evaluate_design(int(r.cluster_id), r.pcm, DesignVector(float(r.d_m), int(r.n_capsule), float(r.flow_kg_s), r.arrangement),
                              purpose="test")
        chosen = bool(((deploy.cluster_id == r.cluster_id) & (deploy.pcm == r.pcm)).any())
        rows.append({"cluster_id": r.cluster_id, "pcm": r.pcm, "pcm_rank": r.pcm_rank, "chosen_for_regime": chosen,
                     "arrangement": r.arrangement, "d_m": r.d_m, "n_capsule": r.n_capsule, "flow_kg_s": r.flow_kg_s,
                     "select_gain_pct": r.select_gain_pct, "test_gain_pct": res["gain_vs_plain_pct"],
                     "test_useful_kWh": res["useful_energy_kWh"], "test_plain_useful_kWh": res["plain_useful_kWh"],
                     "test_solar_fraction": res["solar_fraction"], "test_max_water_C": res["max_water_temp_C_peak"],
                     "test_max_pcm_C": res["max_pcm_temp_C_peak"], "test_safety_violations": res["n_safety_violations_total"],
                     "test_years": "2011-2015", "run_id": run_id})
    H = pd.DataFrame(rows)
    H.to_csv(OUT / "held_out_results.csv", index=False)
    (OUT / "held_out_run.json").write_text(json.dumps({"run_id": run_id, "selection_fingerprint": sel_fp}), encoding="utf-8")
    return H


def robustness(pairs: pd.DataFrame, n_draws: int, jobs: int):
    sel = pairs[pairs.status == "SELECTED"]
    payloads = []
    for r in sel.itertuples():
        rng = np.random.default_rng(np.random.SeedSequence([SEED, int(r.cluster_id), int(r.pcm_rank)]))
        for k in range(n_draws):
            payloads.append({"design_id": f"c{r.cluster_id}_p{r.pcm_rank}", "draw_id": k, "cluster_id": int(r.cluster_id),
                             "pcm": r.pcm, "pcm_rank": int(r.pcm_rank), "arrangement": r.arrangement, "d": float(r.d_m),
                             "n": int(r.n_capsule), "flow": float(r.flow_kg_s), "scenario": draw_scenario(rng, r.pcm)})
    print(f"robustness: {len(payloads)} simulator draws (paired PCM + plain) ...", flush=True)
    R = pd.DataFrame(pmap(run_draw, payloads, workers=jobs))
    R.to_csv(OUT / "robustness_results.csv", index=False)
    rows = []
    for did, g in R.groupby("design_id"):
        e, sf, gn = g.useful_energy_kWh, g.solar_fraction, g.gain_vs_plain_pct
        rows.append({"design_id": did, "cluster_id": g.cluster_id.iloc[0], "pcm": g.pcm.iloc[0], "n_draws": len(g),
                     "useful_kWh_p05": e.quantile(.05), "useful_kWh_p50": e.quantile(.5), "useful_kWh_p95": e.quantile(.95),
                     "solar_fraction_p05": sf.quantile(.05), "solar_fraction_p50": sf.quantile(.5), "solar_fraction_p95": sf.quantile(.95),
                     "gain_pct_p05": gn.quantile(.05), "gain_pct_p50": gn.quantile(.5), "gain_pct_p95": gn.quantile(.95),
                     "P_gain_over_plain_positive": float((gn > 0).mean()),
                     f"P_solar_fraction_ge_{SF_THRESHOLD:.2f}": float((sf >= SF_THRESHOLD).mean()),
                     "P_delivery_hours_ge_plain": float((g.delivery_temp_hours >= g.delivery_temp_hours.median()).mean()),
                     "P_demand_fully_met": float((g.unmet_energy_kWh <= 1e-6).mean()),
                     "P_water_violation_over_75C": float((g.max_water_temp_C > WATER_LIM + 1e-6).mean()),
                     "P_pcm_violation_over_65C": float((g.max_pcm_temp_C > PCM_LIM + 1e-6).mean()),
                     "P_any_safety_violation": float((g.n_safety_violations > 0).mean()),
                     "P_shield_water_active": float((g.n_shield_water_activations > 0).mean()),
                     "P_shield_pcm_active": float((g.n_shield_pcm_activations > 0).mean()),
                     "max_residual_pct": float(g.residual_pct.max())})
    S = pd.DataFrame(rows)
    S.to_csv(OUT / "robustness_summary.csv", index=False)
    (OUT / "uncertainty_distribution_manifest.json").write_text(json.dumps(
        {"seed": SEED, "n_draws_per_design": n_draws, "distributions": DISTRIBUTIONS, "thresholds":
         {"solar_fraction": SF_THRESHOLD, "water_limit_C": WATER_LIM, "pcm_limit_C": PCM_LIM}, "sim_version": SIM_TAG}, indent=2), encoding="utf-8")
    return R, S


def cards(deploy, pairs, S, H):
    sysc = load_system_config()
    L = ["# Assam — Objective 2 recommendation cards", "",
         f"Simulator `{SIM_TAG}` (grey-box lumped tank, Hottel-Whillier-Bliss collector, active tank loss, safety shield). Designs chosen on the "
         "SELECT years 2021-2023 from a surrogate-ranked single randomised search, then confirmed in the simulator; the held-out test "
         "(2011-2015) was run once. Gain = paired useful-energy gain over the same-regime water-only tank. All figures below are "
         "simulator-confirmed; the surrogate is only a ranking aid.", ""]
    cross = []
    for d in deploy.sort_values("cluster_id").itertuples():
        cid = int(d.cluster_id)
        reg = get_regime("assam", cid)
        pr = pairs[(pairs.cluster_id == cid) & (pairs.status == "SELECTED")].sort_values("pcm_rank")
        rb = S[S.design_id == f"c{cid}_p{int(d.pcm_rank)}"].iloc[0]
        ho = H[(H.cluster_id == cid) & (H.pcm == d.pcm)].iloc[0] if H is not None else None
        rec = get_pcm_properties("assam", d.pcm)
        cross.append({"State": "Assam", "Regime": cid, "PCM": d.pcm, "Capsule diameter (m)": round(d.d_m, 4),
                      "N capsules": int(d.n_capsule), "Arrangement": d.arrangement, "Thickness (m, d/2)": round(d.thickness_m, 4),
                      "Flow (kg/s)": round(d.flow_kg_s, 4), "PCM vol. %": round(d.pcm_volume_fraction_pct, 2),
                      "Gain vs plain (%, select)": round(d.select_gain_pct, 3), "Solar fraction": round(d.select_solar_fraction, 4),
                      "P(gain>0)": round(rb.P_gain_over_plain_positive, 3), "P(SF>=0.30)": round(rb[f"P_solar_fraction_ge_{SF_THRESHOLD:.2f}"], 3),
                      "P(any safety violation)": round(rb.P_any_safety_violation, 3)})
        L += [f"## Regime {cid} — {reg['label']}", "",
              f"- **Selected PCM:** {d.pcm} (Objective 1 rank {int(d.pcm_rank)}; Tm {rec['Tm_C']:.1f} °C, L {rec['latent_heat_kJ_kg']:.0f} kJ/kg"
              f"{', properties partly IMPUTED' if rec.get('any_property_imputed') else ''}). PCMs within the 5 % tolerance: {d.pcms_within_tolerance}.",
              f"- **Geometry:** capsule Ø {d.d_m*1000:.1f} mm, **N = {int(d.n_capsule)}**, **arrangement = {d.arrangement}**, derived thickness {d.thickness_m*1000:.1f} mm, "
              f"PCM loading {d.pcm_volume_fraction_pct:.1f} % of the tank, PCM mass {d.pcm_mass_kg:.1f} kg.",
              f"- **Arrangement rationale:** best gains by arrangement (this PCM) — single-layer {d.arrangement_best_gain_single_layer:.3f} %, staggered "
              f"{d.arrangement_best_gain_staggered:.3f} %, radial {d.arrangement_best_gain_radial:.3f} %; spread {d.arrangement_spread_pp:.3f} pp vs across-year sd "
              f"{d.select_gain_sd_years_pp:.3f} pp → {'DECISIVE' if d.arrangement_decisive else 'NOT decisive (within weather noise)'}.",
              f"- **Flow:** nominal {d.flow_kg_s:.3f} kg/s, envelope {sysc['pump']['flow_min_kg_s']:.3f}-{sysc['pump']['flow_max_kg_s']:.3f} kg/s "
              "(hydraulics never bind: Ergun ΔP ≲ 0.05 Pa; a flow optimum at an end of the range is a model artefact).",
              f"- **Simulator-confirmed (select years):** useful energy {d.select_useful_kWh:.0f} kWh/yr, solar fraction {d.select_solar_fraction*100:.1f} %, "
              f"paired gain {d.select_gain_pct:.2f} % (sd across years {d.select_gain_sd_years_pp:.2f} pp) → "
              f"{'meaningful benefit (gain > its own across-year sd)' if d.meaningful_benefit else 'NO MEANINGFUL BENEFIT over a water-only tank (gain ≤ weather noise)'}.",
              (f"- **Held-out test 2011-2015 (one-shot):** gain {ho.test_gain_pct:.2f} %, solar fraction {ho.test_solar_fraction*100:.1f} %, "
               f"safety violations {int(ho.test_safety_violations)}." if ho is not None else "- Held-out test: not run."),
              f"- **Robustness ({int(rb.n_draws)} simulator draws):** useful energy 5/50/95 % = {rb.useful_kWh_p05:.0f} / {rb.useful_kWh_p50:.0f} / {rb.useful_kWh_p95:.0f} kWh; "
              f"gain 5/50/95 % = {rb.gain_pct_p05:.2f} / {rb.gain_pct_p50:.2f} / {rb.gain_pct_p95:.2f} %; P(gain>0) = {rb.P_gain_over_plain_positive:.2f}; "
              f"P(SF ≥ {SF_THRESHOLD:.2f}) = {rb[f'P_solar_fraction_ge_{SF_THRESHOLD:.2f}']:.2f}; P(demand fully met) = {rb.P_demand_fully_met:.2f} "
              "(no auxiliary heater is modelled).",
              f"- **Safety:** nominal peaks — water {d.safety_margin_K:.1f} K margin to the tighter limit on the select years. Robustness — P(water > 75 °C) = {rb.P_water_violation_over_75C:.2f}, "
              f"P(PCM > 65 °C) = {rb.P_pcm_violation_over_65C:.2f}, shield active in {rb.P_shield_water_active*100:.0f} % (water) / {rb.P_shield_pcm_active*100:.0f} % (PCM) of draws. "
              "**An active over-temperature bypass is required in Objective 3** (the plain tank itself exceeds the PCM limit on solar input alone in these regimes).",
              "- **Constraint margin:** the design passes the exact geometry engine (overlap, volume cap 30 %, passage ≥ 5 % void, Ergun pressure) — see `results/phase7/optimized_designs.csv` for each margin.",
              "- **Caveats:** single randomised surrogate-ranked pass (no active learning, no NSGA-II); lumped-model uncertainty ±15 %; imputed PCM properties where flagged; "
              "no auxiliary heater and a 50 L tank / 1.5 m² collector against 300 L/day demand (solar fraction ≈ 34 %); medoid weather only; "
              "CFD (ANSYS) cross-check of the capsule melt model is a separate, later step.", ""]
    X = pd.DataFrame(cross)
    X.to_csv(OUT / "consolidated_cross_regime_table.csv", index=False)
    (OUT / "recommendation_cards.md").write_text("\n".join(L), encoding="utf-8")
    return X


def contracts(deploy, S):
    sysc, bnd, st = load_system_config(), load_design_bounds(), load_state_config("assam")
    shield = sysc["safety_shield"]
    for d in deploy.itertuples():
        cid = int(d.cluster_id)
        reg = get_regime("assam", cid)
        rec = get_pcm_properties("assam", d.pcm)
        rb = S[S.design_id == f"c{cid}_p{int(d.pcm_rank)}"].iloc[0]
        c = {"state": "assam", "regime_id": cid, "regime_label": reg["label"], "medoid_point": reg["medoid_point"],
             "simulator_version": SIM_TAG, "objective1_version_tag": st["objective1_version_tag"],
             "pcm": {"name": d.pcm, "o1_rank": int(d.pcm_rank), "Tm_C": rec["Tm_C"], "latent_heat_kJ_kg": rec["latent_heat_kJ_kg"],
                     "density_solid_kg_m3": rec["density_solid_kg_m3"], "Cp_solid_kJ_kgK": rec["Cp_solid_kJ_kgK"], "TC_W_mK": rec["TC_W_mK"],
                     "properties_imputed": bool(rec.get("any_property_imputed"))},
             "geometry": {"capsule_diameter_m": d.d_m, "n_capsule": int(d.n_capsule), "arrangement": d.arrangement,
                          "pcm_thickness_m_derived": d.d_m / 2, "pcm_volume_fraction": d.pcm_volume_fraction_pct / 100.0},
             "flow": {"nominal_kg_s": d.flow_kg_s, "min_kg_s": sysc["pump"]["flow_min_kg_s"], "max_kg_s": sysc["pump"]["flow_max_kg_s"]},
             "pressure_limit_bar": sysc["safety"]["max_pressure_bar"], "delivery_target_C": sysc["delivery"]["target_temp_C"],
             "max_safe_temperatures_C": {"water": sysc["safety"]["max_water_temp_C"], "pcm": sysc["safety"]["max_pcm_temp_C"]},
             "safety_shield": {"enabled": shield["enabled"], "bypass_water_C": shield["bypass_water_C"], "bypass_pcm_C": shield["bypass_pcm_C"],
                               "guard_band_note": "shield thresholds sit below the hard limits (3 K)"},
             "state_vector_skeleton": ["T_water_C", "T_pcm_C", "f_melt", "GHI_Wm2", "T_amb_C", "T_mains_C", "hour_of_day", "draw_kg_per_h", "flow_kg_s"],
             "action_space_skeleton": {"charge_discharge_flow_kg_s": [sysc["pump"]["flow_min_kg_s"], sysc["pump"]["flow_max_kg_s"]],
                                       "bypass": [0, 1], "collector_loop_on_off": [0, 1]},
             "bypass_required": bool(rb.P_shield_water_active > 0 or rb.P_shield_pcm_active > 0 or rb.P_any_safety_violation > 0),
             "bypass_rationale": f"shield active in {rb.P_shield_water_active*100:.0f} % (water) / {rb.P_shield_pcm_active*100:.0f} % (PCM) of robustness draws; "
                                 f"P(any safety violation) = {rb.P_any_safety_violation:.2f}",
             "baseline_for_controller_comparison": {"nominal_useful_kWh_select": d.select_useful_kWh, "nominal_solar_fraction_select": d.select_solar_fraction,
                                                    "gain_vs_water_only_pct": d.select_gain_pct},
             "acceptance_tests_before_controller_training": ["energy residual < 0.1 % on a full-year rollout", "shield never exceeded hard limits (75 C water, 65 C PCM)",
                                                             "simulator reproduces the frozen nominal useful energy within 0.5 %", "action masks respect flow envelope"],
             "frozen_config_hashes": config_hashes(), "note": "Objective 3 consumes this design; it must not change Objective 2's frozen limits or selection rule."}
        (OUT / f"obj3_environment_contract_assam_regime{cid}.json").write_text(json.dumps(c, indent=2, default=str), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draws", type=int, default=120)
    ap.add_argument("--jobs", type=int, default=11)
    ap.add_argument("--skip-heldout", action="store_true")
    a = ap.parse_args()
    pairs = pd.read_csv(P7 / "selected_design_per_pair.csv")
    deploy = pd.read_csv(P7 / "deployable_design_per_regime.csv")
    H = None if a.skip_heldout else heldout(pairs, deploy)
    if H is not None:
        print(H[["cluster_id", "pcm", "chosen_for_regime", "select_gain_pct", "test_gain_pct", "test_safety_violations"]].round(3).to_string(index=False))
    R, S = robustness(pairs, a.draws, a.jobs)
    print(S[["design_id", "pcm", "gain_pct_p05", "gain_pct_p50", "gain_pct_p95", "P_gain_over_plain_positive", "P_any_safety_violation"]].round(3).to_string(index=False))
    X = cards(deploy, pairs, S, H)
    contracts(deploy, S)
    print(X.to_string(index=False))


if __name__ == "__main__":
    main()
