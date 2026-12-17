"""
scripts/g27_film_sensitivity.py - follow-up to the Fluent cross-check (L8): the node model's capsule water-side film coefficient
h = Nu*k_w/d seems high compared with a nearly stagnant 2-D Fluent capsule. Here the FROZEN designs are re-run on the select years
2020-2021 (never the confirm years) at 3 anchors with the film coefficient multiplied by 1, 0.5, 0.25, 0.1 (done by scaling the water
conductivity that enters ONLY the capsule film term of the kernel). The same-flow water-only twin does not depend on it.
Diagnostic only: never changes the frozen choice. Writes results/g27_film_sensitivity.csv
"""
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.design.space import geometry_bounds, load_space, to_design
from src.io_utils import load_system_config
from src.optimize.baseline import plain_at
from src.optimize.evaluate import STATE, _weather
from src.simulation.run_case import run_case
from src.weather import roles

OUT = Path("results")
sp = load_space()
k0 = load_system_config()["water"]["conductivity_W_mK"]
YEARS = roles.years_for("select")
rows = []
for c in (0, 1, 2):
    ch = json.loads((OUT / f"g10_selection_r{c}.json").read_text(encoding="utf-8"))["chosen"]
    dv = to_design(ch["R_in_m"], ch["fraction"], ch["flow"], ch["arrangement"])
    for scale in (1.0, 0.5, 0.25, 0.1):
        for anchor in ("bottom", "center", "top"):
            gw, ga, tp = [], [], []
            for y in YEARS:
                r = run_case(STATE, c, ch["pcm"], dv, design_bounds=geometry_bounds(), weather=_weather(c, y, "select"),
                             tank_model=sp["model"]["tank_model"], n_nodes=sp["model"]["n_nodes"], stack_anchor=anchor,
                             compute_tes_metrics=True, night_day_stride=0,
                             system_config_overrides={"water": {"conductivity_W_mK": k0 * scale}})
                p = plain_at(c, y, ch["flow"], "select")
                gw.append(r["tes"]["E_del45_window_kWh"] - p["E_del45_window_kWh"])
                ga.append(r["tes"]["E_del45_annual_kWh"] - p["E_del45_annual_kWh"])
                tp.append(r["metrics"]["max_pcm_temp_C"])
            rows.append({"regime": c, "pcm": ch["pcm"], "film_scale": scale, "anchor": anchor,
                         "g_window": float(np.mean(gw)), "g_annual": float(np.mean(ga)), "t_pcm_max": float(max(tp))})
            print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv(OUT / "g27_film_sensitivity.csv", index=False)
