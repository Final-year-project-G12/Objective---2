"""Phase 4 / Task 4: ONE short integrated simulation -- regime C0, 30 consecutive IST days, with spin-up.

Baseline design (first-test values from the config): A_c = 2 m2, V = 500 L, 200 L/day, 50 C delivery.
Weather: the prepared NASA POWER package (read only). Also runs the theta x dt convergence study on the SAME case.
Not a design-grid run and not a performance result for the system: one winter month, one regime.

Usage (from the project root):  python -B scripts/run_short_c0.py
Outputs: results/short_c0_30d/  (refuses to overwrite an existing folder)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from src.collector_fpc import collector_from_config
from src.config_loader import load_config
from src.demand import load_demand
from src.io_weather import load_regime_weather
from src.reporting import daily_table
from src.simulate import run_with_spinup, spinup_settings_from_config
from src.tank_mixed import tank_from_config

START, N_DAYS, CLUSTER = "2016-01-02", 30, 0
OUT = ROOT / "results" / "short_c0_30d"


def main():
    if OUT.exists():
        sys.exit(f"{OUT} already exists; refusing to overwrite results. Move or remove it first.")
    cfg = load_config()
    w = load_regime_weather(CLUSTER, cfg).data
    col, tk, dem = collector_from_config(cfg), tank_from_config(cfg), load_demand(cfg)
    sp = spinup_settings_from_config(cfg)
    tmax, target = float(cfg.get("tank.max_water_temp_C")), float(cfg.get("delivery.target_temp_C"))
    theta0, dt0 = float(cfg.get("numerics.theta")), float(cfg.get("numerics.timestep_s"))

    def go(theta, dt):
        return run_with_spinup(w, tk, col, dem, start_date=START, n_days=N_DAYS, dt_s=dt, T_max_C=tmax, settings=sp,
                               initial_mode=cfg.get("simulation.initial_temperature_mode"), theta=theta, target_C=target)

    prim = go(theta0, dt0)
    daily = daily_table(prim, tk, dt0)

    study = []
    for theta in (1.0, 0.5):
        for dt in (300.0, 150.0, 60.0):
            r = prim if (theta == theta0 and dt == dt0) else go(theta, dt)
            m, cl = r.metrics, r.closure
            study.append(dict(theta=theta, dt_s=dt, spinup_passes=r.spinup.n_passes, T_start_eval_C=r.T_start_eval_C,
                              E_collector_kWh=cl["E_collector_kWh"], E_loss_kWh=cl["E_loss_kWh"], E_draw_kWh=cl["E_load_kWh"],
                              E_curtailed_kWh=cl["E_curtailed_kWh"], DS_event=m["DS_event"], DS_mass=m["DS_mass"], SF=m["SF"],
                              mean_event_T_out_C=m["mean_event_T_out_C"], max_T_tank_C=r.records.T_w_C.max(),
                              residual_rel=cl["residual_rel"], residual_J=cl["residual_J"]))
    study = pd.DataFrame(study)

    OUT.mkdir(parents=True)
    daily.to_csv(OUT / "daily_summary.csv", index=False)
    prim.records.to_csv(OUT / "substeps_primary.csv", index=False)
    prim.spinup.history.to_csv(OUT / "spinup_history_primary.csv", index=False)
    study.to_csv(OUT / "convergence_study.csv", index=False)
    m, cl, s = prim.metrics, prim.closure, prim.spinup
    summary = dict(
        case=dict(regime="C0", point_id=cfg.regime(CLUSTER)["point_id"], start_ist_date=START, n_days=N_DAYS,
                  collector_area_m2=col.area_m2, tank_volume_L=tk.volume_L, demand_L_per_day=cfg.get("demand.scenario_L_per_day"),
                  delivery_C=target, T_max_C=tmax, theta=theta0, dt_s=dt0),
        provisional_parameters=cfg.provisional(),
        spinup=dict(mode=sp.mode, block_days=sp.block_days, tol_K=sp.tol_K, passes=s.n_passes, converged=s.converged,
                    T_initial_C=s.T_initial_C, T_final_C=s.T_final_C, est_remaining_error_K=s.est_remaining_error_K),
        metrics={k: v for k, v in m.items()}, closure={k: float(v) for k, v in cl.items()},
        max_T_tank_C=float(prim.records.T_w_C.max()), T_end_C=float(prim.T_end_C),
        energy_totals_kWh=dict(collector=cl["E_collector_kWh"], loss=cl["E_loss_kWh"], draw=cl["E_load_kWh"],
                               curtailed=cl["E_curtailed_kWh"], delta_stored=cl["delta_stored_J"] / 3.6e6),
        note="Single winter month, single regime, undersized first-test design: a functional integration check, not a performance result.")
    (OUT / "run_summary.json").write_text(json.dumps(summary, indent=2, default=float), encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
