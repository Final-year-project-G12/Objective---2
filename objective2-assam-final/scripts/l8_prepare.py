"""
scripts/l8_prepare.py - L8 (plan section 6, CFD cross-check around the NEW O2 optimum; consistency cross-check, never validation, R17/R19).
1) Node-model single-capsule melting study at the new optimum: one capsule (inner radius of the chosen design), starting solid at 30 C,
   in 70 C water (the plan's Tamil Nadu melting study) with the design through-velocity (0.030 kg/s over the 0.125 m2 tank section)
   and with a conduction-only film (Nu = 2), 6 h, every O1 PCM (savE OM46, savE OM49, n-Tricosane). Same closure as the kernel
   (Wakao-Kaguei film + 0.8 mm aluminium wall + r/(5 k) PCM conduction, x2 liquid enhancement, enthalpy method, Tm +- 1 K).
   -> results/l8_node_capsule.csv
2) The OpenFOAM case configuration cfd_openfoam/configs/assam_l8.yaml: per design the same PCM properties the node model reads
   (data/objective1/pcm_database_assam.csv: Tm, latent heat, densities, cp, TC_W_mK); liquid viscosity and expansion coefficient are
   not in the database -> typical paraffin values marked ASSUMED (as in every state's CFD). Water-side film h = the node-model
   Wakao-Kaguei value at the design flow, T_water 70 C; plus an ideal-wall 70 C bound.
Designs: rank-1 PCM of the O2 selection (n-Tricosane) at each regime's chosen inner radius; the other two O1 PCMs at the median radius.
"""
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.io_utils import get_pcm_properties, get_regime, load_system_config      # noqa: E402
from src.simulation.capsule_enthalpy import pcm_props_from_record                # noqa: E402
from src.simulation.capsule_mass import capsule_masses, wall_cp_per_kg_pcm       # noqa: E402
from src.simulation.heat_transfer import _water_dynamic_viscosity_pa_s as mu_w   # noqa: E402
from src.simulation.tank_model_multinode import _ua_node, _h_of_T, _T_f_of_h     # noqa: E402

cfg = load_system_config(); integ = cfg["pcm_integration"]; water = cfg["water"]
T_W, T0, HOURS, DT = 70.0, 30.0, 6.0, 2.0
A_TANK = 0.125
V_IN = 0.030 / (water["density_kg_m3"] * A_TANK)
WALL = integ["capsule_wall_thickness_m"]
MU_ASSUMED, BETA_ASSUMED = 3.5e-3, 1.0e-3          # ASSUMED (typical paraffin liquid); not in the PCM database


def chosen(c):
    return json.loads((ROOT / f"results/g10_selection_r{c}.json").read_text(encoding="utf-8"))["chosen"]


def node_curve(pcm, r_in, v_in):
    rec = get_pcm_properties("assam", pcm)
    props = pcm_props_from_record(rec, integ["melting_half_width_K"])
    d = 2 * (r_in + WALL)
    m = capsule_masses(1, d, WALL, props.density_kg_m3)
    props = replace(props, wall_cp_J_kgK=wall_cp_per_kg_pcm(m))
    Ts, Tl, L, cps, cpl, x = props.Ts_C, props.Tl_C, props.latent_heat_J_kg, props.cp_solid_J_kgK, props.cp_liquid_J_kgK, props.wall_cp_J_kgK
    h = _h_of_T(T0, Ts, Tl, L, cps, cpl, x); mp = m["m_pcm_kg"]; hist = []
    for k in range(int(HOURS * 3600 / DT)):
        Tp, f = _T_f_of_h(h, Ts, Tl, L, cps, cpl, x)
        ua = _ua_node(1.0, d, np.pi * d * d, v_in, f, water["density_kg_m3"], water["conductivity_W_mK"], water["prandtl"], mu_w(),
                      WALL, integ["capsule_wall_conductivity_W_mK"], props.conductivity_W_mK, integ["liquid_convection_enhancement"],
                      float(integ.get("conduction_coefficient_c", 5.0)))
        h += ua * (T_W - Tp) * DT / mp
        if (k + 1) % 30 == 0:
            Tp, f = _T_f_of_h(h, Ts, Tl, L, cps, cpl, x)
            hist.append(((k + 1) * DT, f, Tp))
    re = water["density_kg_m3"] * v_in * d / mu_w()
    h_film = (2.0 + 1.1 * re ** 0.6 * water["prandtl"] ** (1 / 3)) * water["conductivity_W_mK"] / d
    return pd.DataFrame(hist, columns=["time_s", "f", "T_C"]), h_film, rec


def main():
    ch = {c: chosen(c) for c in range(4)}
    r_med = float(np.median([ch[c]["R_in_m"] for c in range(4)]))
    pcms = get_regime("assam", 0)["pcm_shortlist"]
    designs = {f"r{c}": (c, ch[c]["pcm"], float(ch[c]["R_in_m"])) for c in range(4)}
    for p in pcms:
        if p != ch[0]["pcm"]:
            tag = "om46" if "OM46" in p else ("om49" if "OM49" in p else "c23")
            designs[f"med_{tag}"] = (-1, p, r_med)
    rows, of_designs, of_props = [], {}, {}
    for name, (c, pcm, r_in) in designs.items():
        for label, v in (("design_flow", V_IN), ("Nu2", 0.0)):
            df, hf, rec = node_curve(pcm, r_in, v)
            for t in (600, 1800, 3600, 7200, 10800, 21600):
                a = df.iloc[(df.time_s - t).abs().argmin()]
                rows.append({"design": name, "regime": c, "pcm": pcm, "R_in_mm": r_in * 1000, "film": label, "h_film_W_m2K": hf,
                             "time_s": t, "f_node": a.f, "T_node_C": a.T_C})
            df.assign(design=name, film=label).to_csv(ROOT / f"results/l8_node_curve_{name}_{label}.csv", index=False)
            if label == "design_flow":
                of_designs[name] = {"regime": c, "pcm": pcm, "inner_radius_m": r_in, "h_W_m2K": float(hf)}
        of_props[pcm] = {"Tm_C": float(rec["Tm_C"]), "latent_J_kg": float(rec["latent_heat_kJ_kg"]) * 1000,
                         "k_solid": float(rec["TC_W_mK"]), "k_liquid": float(rec["TC_W_mK"]),
                         "rho_solid": float(rec["density_solid_kg_m3"]), "rho_liquid": float(rec["density_liquid_kg_m3"]),
                         "cp_solid": float(rec["Cp_solid_kJ_kgK"]) * 1000, "cp_liquid": float(rec["Cp_liquid_kJ_kgK"]) * 1000,
                         "mu_Pa_s": MU_ASSUMED, "beta_1_K": BETA_ASSUMED,
                         "source": "pcm_database_assam.csv (node-model values); mu and beta ASSUMED (typical paraffin)"}
    pd.DataFrame(rows).to_csv(ROOT / "results/l8_node_capsule.csv", index=False)
    old = yaml.safe_load((ROOT / "cfd_openfoam/configs/assam_cases.yaml").read_text(encoding="utf-8"))
    cfg_of = {"openfoam": old["openfoam"], "capsule_wall": old["capsule_wall"], "melting_half_width_K": old["melting_half_width_K"],
              "designs": {k: {"regime": v["regime"], "pcm": v["pcm"], "inner_radius_m": v["inner_radius_m"]} for k, v in of_designs.items()},
              "pcm_properties": of_props,
              "scenarios": {"charge_70": {"bc": "fixedWall", "T_init_C": T0, "T_wall_C": T_W, "end_time_s": 21600},
                            **{f"conv70_{k}": {"bc": "convective", "T_init_C": T0, "T_water_C": T_W, "h_W_m2K": round(v["h_W_m2K"], 2),
                                               "end_time_s": 21600} for k, v in of_designs.items()}}}
    (ROOT / "cfd_openfoam/configs/assam_l8.yaml").write_text(yaml.safe_dump(cfg_of, sort_keys=False, allow_unicode=True), encoding="utf-8")
    out = pd.DataFrame(rows)
    print(out[out.time_s.isin([1800, 3600, 21600])].pivot_table(index=["design", "film"], columns="time_s", values="f_node").round(3))
    print({k: round(v["h_W_m2K"], 1) for k, v in of_designs.items()}, "median R_in mm", round(r_med * 1000, 2))


if __name__ == "__main__":
    main()
