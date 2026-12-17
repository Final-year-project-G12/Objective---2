"""
scripts/l4_sensitivity.py - plan level L4 / step O2-6: one-at-a-time sensitivity table (collector, mains, demand, stack anchor, PCM
properties) on the paired gain against the same-flow water-only twin. Reference design per regime: the L3 verification design V30
(R_in 30 mm, 30 % PCM, staggered, flow 0.030 kg/s, rank-1 O1 PCM; chosen before any search), explore years 2016-2019, 150 s, centre
anchor unless the variant is the anchor. Every variant changes the PCM tank AND its water-only twin identically.
Report only: it feeds no selection, band or funnel (the band recipe is frozen in docs/REBUILD_COMMON100L.md section 5).
Run late (2026-11-29, after L5-L7 had started); declared in docs/REBUILD_COMMON100L.md section 3d.
Usage: python scripts/l4_sensitivity.py <cluster_id>  -> results/l4_sensitivity_r<c>.csv
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.design.box import flow_fixed                     # noqa: E402
from src.design.space import geometry_bounds, to_design   # noqa: E402
from src.io_utils import get_pcm_properties, get_regime, load_system_config   # noqa: E402
from src.simulation.run_case import run_case              # noqa: E402
from src.weather import roles                             # noqa: E402
from src.weather.inventory import CURRENT_MEDOIDS         # noqa: E402

OBJ = ("g_window", "g_annual", "d_overheat")


def gains(cid, pcm, dv, years, anchor="center", pcm_over=None, mains=None, vol=1.0, sys_over=None):
    per = []
    for y in years:
        w = roles.load_point_year("assam", cid, CURRENT_MEDOIDS[cid], y, "explore")
        ov = {"solver": {"timestep_s": 150.0}}
        if sys_over:
            ov.update(sys_over)
        kw = dict(design_bounds=geometry_bounds(), weather=w, tank_model="multinode", n_nodes=10, stack_anchor=anchor,
                  compute_tes_metrics=True, night_day_stride=0, record_hourly=False, volume_multiplier=vol,
                  mains_temp_override_C=mains, system_config_overrides=ov)
        r = run_case("assam", cid, pcm, dv, pcm_record_overrides=pcm_over, **kw)
        p = run_case("assam", cid, None, dv, **kw)
        per.append({"g_window": r["tes"]["E_del45_window_kWh"] - p["tes"]["E_del45_window_kWh"],
                    "g_annual": r["tes"]["E_del45_annual_kWh"] - p["tes"]["E_del45_annual_kWh"],
                    "d_overheat": (r["metrics"]["shield_water_h"] + r["metrics"]["shield_pcm_h"]) - p["metrics"]["shield_water_h"],
                    "plain_E_del45_annual": p["tes"]["E_del45_annual_kWh"]})
    return pd.DataFrame(per).mean()


def main(cid):
    reg = get_regime("assam", cid)
    pcm, t_m = reg["pcm_shortlist"][0], float(reg["T_mains_est_C"])
    rec = get_pcm_properties("assam", pcm)
    col = load_system_config()["collector"]
    dv = to_design(0.030, 0.30, flow_fixed(), "staggered")
    years = roles.years_for("explore")
    V = {"base": {},
         "FRta-10%": {"sys_over": {"collector": {"fr_tau_alpha": col["fr_tau_alpha"] * 0.9}}},
         "FRta+10%": {"sys_over": {"collector": {"fr_tau_alpha": col["fr_tau_alpha"] * 1.1}}},
         "FRUL-20%": {"sys_over": {"collector": {"fr_ul_W_m2K": col["fr_ul_W_m2K"] * 0.8}}},
         "FRUL+20%": {"sys_over": {"collector": {"fr_ul_W_m2K": col["fr_ul_W_m2K"] * 1.2}}},
         "mains-2K": {"mains": t_m - 2.0}, "mains+2K": {"mains": t_m + 2.0},
         "demand x0.8": {"vol": 0.8}, "demand x1.2": {"vol": 1.2},
         "anchor bottom": {"anchor": "bottom"}, "anchor top": {"anchor": "top"},
         "latent-10%": {"pcm_over": {"latent_heat_kJ_kg": rec["latent_heat_kJ_kg"] * 0.9}},
         "latent+10%": {"pcm_over": {"latent_heat_kJ_kg": rec["latent_heat_kJ_kg"] * 1.1}},
         "k-20%": {"pcm_over": {"TC_W_mK": rec["TC_W_mK"] * 0.8}}, "k+20%": {"pcm_over": {"TC_W_mK": rec["TC_W_mK"] * 1.2}}}
    rows, base = [], None
    for name, kw in V.items():
        m = gains(cid, pcm, dv, years, **kw)
        if name == "base":
            base = m
        rows.append({"regime": cid, "pcm": pcm, "variant": name, **m.to_dict(),
                     **{f"delta_{o}": m[o] - base[o] for o in OBJ}})
        print(cid, name, round(m["g_window"], 1), flush=True)
    pd.DataFrame(rows).to_csv(ROOT / "results" / f"l4_sensitivity_r{cid}.csv", index=False)


if __name__ == "__main__":
    main(int(sys.argv[1]))
