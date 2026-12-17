"""L8 gate (plan roadmap L8: 'Fluent consistent with the node-model ranking') for the seven-criteria study: Spearman rank correlation
between the node-model paired g_window (select years, node_model_results.json) and the Fluent 2-D proxy heat given to the water in
the 2 h discharge (end of *_discharge_timeseries.csv). Writes ansys/criteria_common/l8_gate_ranking.csv."""
import json
from pathlib import Path
import pandas as pd
from scipy.stats import spearmanr
A = Path(__file__).resolve().parents[1]
rows = []
for f in sorted(A.glob("criteria_[0-9]_*")):
    ts = f / f"{f.name}_discharge_timeseries.csv"
    nm = json.loads((f / "node_model_results.json").read_text(encoding="utf-8"))
    g = nm.get("g_window_kWh_yr")
    row = {"criterion": f.name, "node_g_window_kWh_yr": g}
    if ts.exists():
        d = pd.read_csv(ts)
        row.update(fluent_heat_to_water_kJ_per_m=float(d.heat_to_water_kJ_per_m.iloc[-1]),
                   fluent_pcm_released_kJ_per_m=float(d.pcm_energy_released_kJ_per_m.iloc[-1]),
                   fluent_final_liquid_fraction=float(d.liquid_fraction.iloc[-1]), fluent_minutes=float(d.minute.iloc[-1]))
    rows.append(row)
t = pd.DataFrame(rows)
ok = t.dropna(subset=["fluent_pcm_released_kJ_per_m", "node_g_window_kWh_yr"])
rho_h = spearmanr(ok.node_g_window_kWh_yr, ok.fluent_heat_to_water_kJ_per_m)[0] if len(ok) > 2 else float("nan")
rho_p = spearmanr(ok.node_g_window_kWh_yr, ok.fluent_pcm_released_kJ_per_m)[0] if len(ok) > 2 else float("nan")
t["spearman_node_vs_fluent_heat_to_water"] = rho_h
t["spearman_node_vs_fluent_pcm_released"] = rho_p
t.to_csv(A / "criteria_common" / "l8_gate_ranking.csv", index=False)
print(t.round(3).to_string(index=False)); print("n =", len(ok), "rho heat-to-water", round(rho_h, 3), "rho pcm released", round(rho_p, 3))
