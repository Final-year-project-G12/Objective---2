"""ANSYS Fluent CFD vs lumped-capsule comparison -> results/plots/fig70_*.png, results/cfd/cfd_vs_lumped.csv
Duty (identical in both): capsule 30 C solid, surrounding water 55 C, Ts=46 C / Tl=51 C (5 K mushy band), savE OM46 O1 properties (Cp 2.6, rho 898.5, k 0.35, L 177 kJ/kg)."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from src.io_utils import load_system_config, get_pcm_properties
from src.simulation.capsule_enthalpy import pcm_props_from_record, enthalpy_of_temperature, temperature_and_liquid_fraction_of_enthalpy
from src.simulation.capsule_mass import capsule_masses
from src.simulation.heat_transfer import ua_eff_total_w_k
from dataclasses import replace
RUNS = ROOT / "cfd_ansys/runs"; OUT = ROOT / "results/plots"; CF = ROOT / "results/cfd"; CF.mkdir(parents=True, exist_ok=True)
TW, T0, V = 55.0, 30.0, 3.3e-4

def lumped(cid, t_end=3600, dt=1.0):
    c = json.load(open(ROOT / f"results/phase8/obj3_environment_contract_assam_regime{cid}.json")); d = c["geometry"]["capsule_diameter_m"]
    cfg = load_system_config(); rec = dict(get_pcm_properties("assam", "savE® OM46"))
    rec.update(Tm_C=48.5, density_solid_kg_m3=898.5, density_liquid_kg_m3=898.5, Cp_solid_kJ_kgK=2.6, Cp_liquid_kJ_kgK=2.6, Cp_avg_kJ_kgK=2.6)
    props = pcm_props_from_record(rec, 2.5)
    wall = cfg["pcm_integration"]["capsule_wall_thickness_m"]; ms = capsule_masses(1, d, wall, props.density_kg_m3)
    area = 4 * np.pi * (d / 2) ** 2
    h = enthalpy_of_temperature(T0, props); t = 0.0; out = []
    while t <= t_end:
        Tp, f = temperature_and_liquid_fraction_of_enthalpy(h, props); out.append((t, f))
        ua = ua_eff_total_w_k(1, d, area, V, props, f, cfg)
        h += ua * (TW - Tp) * dt / ms["m_pcm_kg"]; t += dt
    return pd.DataFrame(out, columns=["time_s", "liquid_fraction"]), d

def t_at(df, x):
    g = df[df.liquid_fraction >= x]; return float(g.time_s.iloc[0]) if len(g) else float("nan")

rows = []; fig, ax = plt.subplots(1, 3, figsize=(14, 4), sharey=True)
for cid in (0, 1, 2):
    L, d = lumped(cid); ax[cid].plot(L.time_s / 60, L.liquid_fraction, "k--", label="lumped capsule model (O2)")
    f = RUNS / f"r{cid}_OM46_melt_history.csv"
    row = {"regime": cid, "capsule_d_mm": 1000 * d}
    for x in (.1, .5, .9): row[f"lumped_t{int(x*100)}_min"] = t_at(L, x) / 60
    if f.exists():
        C = pd.read_csv(f); C = C[C.T_capsule_mean_K < 400]
        ax[cid].plot(C.time_s / 60, C.liquid_fraction, "o-", color="#D55E00", label="ANSYS Fluent (2-D, enthalpy-porosity)")
        for x in (.1, .5, .9): row[f"cfd_t{int(x*100)}_min"] = t_at(C, x) / 60
        row["cfd_final_liquid_fraction"] = float(C.liquid_fraction.iloc[-1]); row["cfd_end_time_min"] = float(C.time_s.iloc[-1] / 60)
    fv = RUNS / f"r{cid}_OM46_v10x_melt_history.csv"
    if fv.exists():
        V10 = pd.read_csv(fv); V10 = V10[V10.T_capsule_mean_K < 400]; ax[cid].plot(V10.time_s / 60, V10.liquid_fraction, "s--", color="#009E73", ms=3, label="CFD, 10x inlet velocity"); row["cfd_v10x_final_liquid_fraction"] = float(V10.liquid_fraction.iloc[-1]); row["cfd_v10x_end_time_min"] = float(V10.time_s.iloc[-1] / 60)
    rows.append(row); ax[cid].set_title(f"Regime {cid}: capsule d = {1000*d:.1f} mm"); ax[cid].set_xlabel("Time (min)")
ax[0].set_ylabel("Capsule liquid fraction"); ax[0].legend(frameon=False, fontsize=8)
fig.suptitle("Capsule melt: lumped model vs CFD (55 C water, savE OM46)", fontweight="bold"); fig.tight_layout(); fig.savefig(OUT / "fig70_cfd_vs_lumped_melt.png", dpi=150)
df = pd.DataFrame(rows); df.to_csv(CF / "cfd_vs_lumped.csv", index=False); print(df.round(2).to_string())
