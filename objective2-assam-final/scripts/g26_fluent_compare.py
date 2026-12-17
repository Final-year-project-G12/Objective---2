"""
scripts/g26_fluent_compare.py - L8 consistency cross-check (rule R19: a cross-check, NOT validation, never used to choose a design).
Same scenario in the node-model capsule closure and in the 2-D Fluent half-slice runs: one capsule of the frozen design, initially solid at 30 C,
immersed in water held at 55 C with the design-flow through-velocity, 1 h. The node model uses its own capsule UA (Wakao-Kaguei film + wall +
r/(5 k) PCM conduction) and the enthalpy method; Fluent solves enthalpy-porosity melting with buoyancy off. Writes results/g26_fluent_crosscheck.csv.
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dataclasses import replace
from src.design.space import to_design
from src.io_utils import get_pcm_properties, load_system_config
from src.simulation.capsule_enthalpy import pcm_props_from_record
from src.simulation.capsule_mass import capsule_masses, wall_cp_per_kg_pcm
from src.simulation.heat_transfer import _water_dynamic_viscosity_pa_s as mu_w
from src.simulation.tank_model_multinode import _ua_node, _h_of_T, _T_f_of_h

cfg = load_system_config(); integ = cfg["pcm_integration"]; water = cfg["water"]
T_W, T0 = 55.0, 30.0
A_TANK = 0.125                                         # m2, 100 L tank with H/D = 2 (D = 0.399 m)
V_IN = 0.030 / (water["density_kg_m3"] * A_TANK)
rows = []
for c in (0, 1, 2):
    ch = json.loads(Path(f"results/g10_selection_r{c}.json").read_text(encoding="utf-8"))["chosen"]
    props = pcm_props_from_record(get_pcm_properties("assam", ch["pcm"]), integ["melting_half_width_K"])
    dv = to_design(ch["R_in_m"], ch["fraction"], ch["flow"], ch["arrangement"])
    wall = integ["capsule_wall_thickness_m"]
    m = capsule_masses(1, dv.capsule_diameter_m, wall, props.density_kg_m3)
    props = replace(props, wall_cp_J_kgK=wall_cp_per_kg_pcm(m))
    Ts, Tl, L, cps, cpl, x = props.Ts_C, props.Tl_C, props.latent_heat_J_kg, props.cp_solid_J_kgK, props.cp_liquid_J_kgK, props.wall_cp_J_kgK
    def run_node(v_in):
      h = _h_of_T(T0, Ts, Tl, L, cps, cpl, x); mp = m["m_pcm_kg"]; dt = 2.0; hist = []
      for k in range(1800):
        Tp, f = _T_f_of_h(h, Ts, Tl, L, cps, cpl, x)
        ua = _ua_node(1.0, dv.capsule_diameter_m, (np.pi * dv.capsule_diameter_m ** 2), v_in, f, water["density_kg_m3"], water["conductivity_W_mK"], water["prandtl"],
                      mu_w(), wall, integ["capsule_wall_conductivity_W_mK"], props.conductivity_W_mK, integ["liquid_convection_enhancement"],
                      float(integ.get("conduction_coefficient_c", 5.0)))
        h += ua * (T_W - Tp) * dt / mp
        if (k + 1) % 90 == 0:
            Tp, f = _T_f_of_h(h, Ts, Tl, L, cps, cpl, x); hist.append(((k + 1) * dt, f, Tp))
      return pd.DataFrame(hist, columns=["time_s", "f_node", "T_node_C"])
    nm, nm0 = run_node(V_IN), run_node(0.0)
    cf = pd.read_csv(f"cfd_ansys/runs/a{c}_OM46_melt_history.csv")
    cf["T_cfd_C"] = cf.T_capsule_mean_K - 273.15
    for t in (600.0, 1800.0, 3600.0):
        a = nm.iloc[(nm.time_s - t).abs().argmin()]; b = cf.iloc[(cf.time_s - t).abs().argmin()]
        a0 = nm0.iloc[(nm0.time_s - t).abs().argmin()]
        rows.append({"regime": c, "time_s": t, "f_node_model": a.f_node, "f_node_model_Nu2": a0.f_node, "f_fluent": b.liquid_fraction, "f_diff": b.liquid_fraction - a.f_node,
                     "T_node_C": a.T_node_C, "T_fluent_C": b.T_cfd_C, "R_capsule_mm": dv.capsule_diameter_m * 500})
out = pd.DataFrame(rows); out.to_csv("results/g26_fluent_crosscheck.csv", index=False); print(out.round(3).to_string(index=False))
