"""
scripts/r26_categories_check.py   (diagnostic, NOT a selection step; ported from Tamil Nadu c13_categories_check.py)
================================================================================================================
PCM tank minus water-only tank in EVERY reported category, at several daily demands, on the common plant (100 L tank, 2.0 m2).
Design R_in 40 mm, 30 %, staggered, 0.030 kg/s, centre anchor, rank-1 O1 PCM, explore year 2017, dt 150 s, night scenarios every 30th day.
Categories: delivered 45 C energy (window, annual), solar fraction, hold time, serve time, share of the day served at 45 C, safety-shield
hours and water peak. The demand is scaled from the CURRENT demand file total (175 L/day), so the labels are the real L/day.
Usage: python scripts/r26_categories_check.py <cluster_id>  -> results/r26_categories_r<id>.csv
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import io_utils                                   # noqa: E402
from src.design.space import geometry_bounds, to_design    # noqa: E402
from src.simulation.run_case import run_case               # noqa: E402
from src.weather import roles                              # noqa: E402
from src.weather.inventory import CURRENT_MEDOIDS          # noqa: E402

STATE = "rajasthan"
DEMANDS = (100, 150, 175, 200, 300)
YEAR = 2017


def main(cid):
    base_l = float(io_utils.load_demand_profile(STATE)["draw_volume_L"].sum())     # 175 L/day on the current file
    pcm = io_utils.o1_top3(STATE)[cid][0]
    dv = to_design(0.040, 0.30, 0.030, "staggered")
    w = roles.load_point_year(STATE, cid, CURRENT_MEDOIDS[cid], YEAR, "explore")
    rows = []
    for q in DEMANDS:
        kw = dict(design_bounds=geometry_bounds(), weather=w, tank_model="multinode", n_nodes=10, compute_tes_metrics=True,
                  night_day_stride=30, volume_multiplier=q / base_l, system_config_overrides={"solver": {"timestep_s": 150.0}})
        p, b = run_case(STATE, cid, pcm, dv, **kw), run_case(STATE, cid, None, dv, **kw)
        tp, tb, mp, mb = p["tes"], b["tes"], p["metrics"], b["metrics"]
        rows.append({"regime": cid, "pcm": pcm, "demand_L_day": q,
                     "delivered_window_kWh": tp["E_del45_window_kWh"] - tb["E_del45_window_kWh"],
                     "delivered_annual_kWh": tp["E_del45_annual_kWh"] - tb["E_del45_annual_kWh"],
                     "solar_fraction": mp["solar_fraction"] - mb["solar_fraction"],
                     "hold_h": tp["tau_hold_mean_h"] - tb["tau_hold_mean_h"],
                     "serve_h": tp["tau_serve_mean_h"] - tb["tau_serve_mean_h"],
                     "serve_frac_45": tp["serve_frac_45_mean"] - tb["serve_frac_45_mean"],
                     "shield_h": (mp["shield_water_h"] + mp["shield_pcm_h"]) - mb["shield_water_h"],
                     "peak_water_C": mp["max_water_temp_C"] - mb["max_water_temp_C"]})
        print(cid, q, flush=True)
    pd.DataFrame(rows).to_csv(Path(__file__).resolve().parent.parent / "results" / f"r26_categories_r{cid}.csv", index=False)


if __name__ == "__main__":
    main(int(sys.argv[1]))
