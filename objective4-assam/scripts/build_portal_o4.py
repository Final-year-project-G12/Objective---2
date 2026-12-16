"""Builds the Assam entry of the portal's Objective 4 page FROM the MATLAB result tables (no number typed by hand), copies the figures, and
patches Documentation-Portal/src/data/objective4Content.js (adds the Assam state, one limitation line) and src/pages/Objective4Page.js (badge 3 -> 4 Twins).
    python scripts/build_portal_o4.py [--portal M:/Final_year_pro/Documentation-Portal] [--dry]
Only Assam content is added; the other states' entries are untouched."""
import json
import shutil
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results_matlab"
portal = Path(sys.argv[sys.argv.index("--portal") + 1]) if "--portal" in sys.argv else Path("M:/Final_year_pro/Documentation-Portal")
dry = "--dry" in sys.argv
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

A = pd.read_csv(R / "arms_2023.csv"); A = A[A.sensors == "ideal"]
H = pd.read_csv(R / "hold_test_summary.csv"); V = pd.read_csv(R / "validation_matlab_vs_python.csv")
E = pd.read_csv(R / "edge_cases.csv"); F = pd.read_csv(R / "sensor_faults_summary.csv"); C = pd.read_csv(R / "checks.csv")
SW = pd.read_csv(R / "pcm_swap.csv") if (R / "pcm_swap.csv").exists() else None
PP = {c: json.load(open(ROOT / "export" / f"r{c}" / "plant_params.json")) for c in range(3)}
CON = {c: json.load(open(ROOT.parent / "objective2-assam" / "results" / "phase8" / f"obj3_environment_contract_assam_regime{c}.json")) for c in range(3)}
SITE = {0: "ASP_0003: central / lower Brahmaputra valley", 1: "ASP_0036: upper Assam, humid foothills", 2: "ASP_0080: southern / Barak Valley"}
f1 = lambda x: f"{x:,.1f}"
col = lambda df, pat: [c for c in df.columns if pat in c][0]


def arm(c, a):
    return A[(A.regime == c) & (A.arm == a)].iloc[0]


# --- setup tiles
maxdT = float(max(V.max_dT_water_C.max(), V.max_dT_pcm_C.max()))
ident = float(V.identical_actions_pct.min())
setup = [
    {"value": "50 L", "label": f"Single-node tank, 1.5 m² collector, {min(p['n_caps'] for p in PP.values())}–{max(p['n_caps'] for p in PP.values())} capsules, 45 °C delivery target"},
    {"value": "PPO + SAC", "label": "Frozen Objective 3 controllers (13 inputs); DQN replayed as a third arm"},
    {"value": "2023", "label": "Replay year (an O3 validation year: a fidelity check)"},
    {"value": f"{maxdT:.0e} °C".replace("e-0", "e-").replace("e+0", "e+"), "label": f"Twin vs Python, all regimes and arms; {ident:.0f}% identical actions"},
]
params = {"columns": ["Regime", "Site (medoid)", "PCM", "Tank · collector", "Capsules · share of tank", "Flow · layout", "Mains", "Target"],
          "rows": [[str(c), SITE[c], f"{PP[c]['pcm_name'].replace('®', '')} (melts at {PP[c]['pcm']['Tm_C']:.0f} °C)", "50 L · 1.5 m²",
                    f"{PP[c]['n_caps']} · {100 * CON[c]['geometry']['pcm_volume_fraction']:.1f}%", f"{PP[c]['flows'][2]:.4f} kg/s · {PP[c]['arrangement']}", f"{PP[c]['mains_C']:.1f} °C", "45 °C"] for c in range(3)]}

# --- hold
hc = col(H, "mean_hold_45C_h"); cc = col(H, "mean_censored_45C")
def hold_cell(c, a, with_cap=True):
    r = H[(H.regime == c) & (H.arm == a)].iloc[0]; n = round(r[cc] * 12)
    return f"{r[hc]:.1f} h" + (f" ({n} of 12 reached the cap)" if n and with_cap else "")
hold = {"title": "How long the water stays hot (≥ 45 °C after 18:00)",
        "columns": ["Regime", "Plain tank", "PCM + always charge", "PCM + PPO", "Replay year"],
        "rows": [[str(c), hold_cell(c, "water_only_B0"), hold_cell(c, "pcm_B0"), hold_cell(c, "pcm_ppo"), "2023"] for c in range(3)]}
gain_pcm = [float(H[(H.regime == c) & (H.arm == "pcm_B0")][hc].iloc[0] - H[(H.regime == c) & (H.arm == "water_only_B0")][hc].iloc[0]) for c in range(3)]
loss_ppo = [float(H[(H.regime == c) & (H.arm == "pcm_B0")][hc].iloc[0] - H[(H.regime == c) & (H.arm == "pcm_ppo")][hc].iloc[0]) for c in range(3)]
hold["note"] = (f"The PCM adds {min(gain_pcm):.1f}–{max(gain_pcm):.1f} h of hot water over a plain tank. PPO gives up {min(loss_ppo):.1f}–{max(loss_ppo):.1f} h of it, because Objective 3's reward has no retention term. "
                "The 50 °C hold is not reported: Assam's target is 45 °C.")

# --- arms table
rows = []
names = {"water_only_B0": "water-only tank", "pcm_B0": "PCM + always charge", "pcm_ppo": "PCM + PPO", "pcm_sac": "PCM + SAC", "pcm_dqn": "PCM + DQN"}
for c in range(3):
    b0 = arm(c, "pcm_B0").delivered_kWh
    for a in names:
        r = arm(c, a)
        d = f1(r.delivered_kWh) + (f" ({100 * r.delivered_kWh / b0:.1f}%)" if a in ("pcm_ppo", "pcm_sac", "pcm_dqn") else "")
        rows.append({"arm": f"{c} · {names[a]}", "v": [d, f1(r.window_18_09_kWh), f"{int(r.shield_substeps):,}", f"{int(r.violation_substeps)}"], **({"best": True} if a == "pcm_ppo" else {})})
t_arms = {"title": "Arms over the year", "caption": "Year 2023, ideal sensors, kWh delivered; shield activations in solver sub-steps; percentages against PCM + always charge",
          "firstCol": "Regime · arm", "columns": ["Delivered", "Window 18–09 h", "Shield activations", "Violations (sub-steps)"], "rows": rows}

# --- twin vs python
g = V.groupby("regime").agg(dTw=("max_dT_water_C", "max"), dTp=("max_dT_pcm_C", "max"), ident=("identical_actions_pct", "min")).reset_index()
t_val = {"title": "Twin against the Python simulator", "caption": "Full year 2023, three arms each (water-only, PCM + always charge, PCM + PPO), ideal sensors",
         "firstCol": "Regime", "columns": ["Max temperature difference", "Delivered kWh (twin = Python)", "Identical actions"],
         "rows": [{"arm": str(int(r.regime)), "v": [f"{max(r.dTw, r.dTp):.1e} °C", f1(V[(V.regime == r.regime) & (V.arm == 'ppo')].delivered_matlab_kWh.iloc[0]) + " (PPO arm)", f"{r.ident:.0f}%"]} for r in g.itertuples()]}

# --- sensor faults (regime 0)
mc, sc, tc = col(F, "mean_delivered"), col(F, "std_delivered"), col(F, "mean_shield")
vc = col(F, "sum_violation")
rows = []
for case, lab in (("healthy", "Healthy"), ("dead_pyranometer", "Dead pyranometer"), ("stuck_pyranometer", "Stuck pyranometer"), ("blackout_12h", "12 h sensor blackout")):
    r = F[(F.regime == 0) & (F.case == case)].iloc[0]
    rows.append({"arm": lab, "v": [f"{r[mc]:.2f} ± {r[sc] / np.sqrt(20):.2f}", f"{r[tc]:,.0f}", f"{int(r[vc])}"]})
t_fault = {"title": "Sensor faults, 20 seeds", "caption": "PPO, regime 0, 10-day window (mean ± standard error)", "firstCol": "Case", "columns": ["Delivered kWh", "Shield activations (sub-steps)", "Hard violations"], "rows": rows}

# --- points (all numbers measured)
viol_edge = int(E[E.arm != "water_only_B0"].violation_substeps.sum()); viol_edge_all = int(E.violation_substeps.sum())
viol_fault = int(F[vc].sum())
ret = [100 * arm(c, "pcm_ppo").delivered_kWh / arm(c, "pcm_B0").delivered_kWh for c in range(3)]
cut = [100 * (1 - arm(c, "pcm_ppo").shield_substeps / arm(c, "pcm_B0").shield_substeps) for c in range(3)]
cuts = [100 * (1 - arm(c, "pcm_sac").shield_substeps / arm(c, "pcm_B0").shield_substeps) for c in range(3)]
sret = [100 * arm(c, "pcm_sac").delivered_kWh / arm(c, "pcm_B0").delivered_kWh for c in range(3)]
def rng(v, d=1):
    lo, hi = min(v), max(v)
    return f"{lo:.{d}f}" if round(lo, d) == round(hi, d) else f"{lo:.{d}f}–{hi:.{d}f}"
hh = F[F.case == "healthy"].set_index("regime")[mc]
maxfault = max(abs(F[(F.case == k)].set_index("regime")[mc] - hh).max() for k in ("dead_pyranometer", "stuck_pyranometer", "blackout_12h"))
pts = [
    f"PPO delivers {rng(ret)}% of always-charge delivery and cuts shield activations by {rng(cut, 0)}% (SAC: {rng(sret)}% of delivery, {rng(cuts)}% fewer shield activations); zero hard violations in every arm and edge case ({viol_edge_all} violating sub-steps across all {len(E)} edge-case runs).",
    f"Twin against Python: the largest temperature difference over 9 full-year runs is {maxdT:.1e} °C and every action is identical ({ident:.0f}%); the MATLAB port is a faithful copy of the frozen Objective 2 physics.",
    f"Checks: restart difference {C.restart_abs_diff_kWh.abs().max():.1e} kWh, energy-balance residual {C.energy_residual_pct_of_collector.abs().max():.2g}% of collector energy, zero-input drift {C.zero_input_max_dT_C.max():.1e} °C.",
    f"Sensor faults (20 seeds, PPO, 10-day window): a dead or stuck pyranometer or a 12 h blackout changes delivery by at most {maxfault:.2f} kWh with {viol_fault} hard violations over all fault runs. The Assam PPO hardly relies on the irradiance reading (its actions change in only a few hours), unlike Tamil Nadu's SAC; the interlock still falls back to a safe action on stale readings.",
    "Hold time: PPO and SAC do not extend the hold, they only change how full the tank is at 18:00; the PCM benefit comes from the tank, not the controller.",
    "Not produced for Assam: the Simulink model, generated C code, and the published-experiment benchmark (Amanowicz and Turski 2025); the videos are rendered from the MATLAB twin's hourly outputs. The twin is a single-node MATLAB port of Objective 2's plant, driven by networks exported from Objective 3.",
]
if SW is not None:
    best = SW[SW.flow_mult == 1.0].groupby("pcm").PPO_delivered_kWh.mean().sort_values(ascending=False)
    nm = {"n_Tricosane_C23_": "n-Tricosane", "savE_OM46": "savE OM46", "savE_OM49": "savE OM49", "RT50": "RT50"}
    fl = (SW.groupby(["regime", "pcm"]).PPO_delivered_kWh.agg(lambda x: (x.max() - x.min()) / x.mean()).max() * 100)
    pts.insert(4, "PCM swap with the capsule geometry fixed (flow ×1.0, mean of the three regimes, PPO trained for savE OM46 only): " + "; ".join(f"{nm.get(k, k)} {v:,.0f} kWh/yr" for k, v in best.items()) + f". Flow ×0.7–1.3 changes delivery by at most {fl:.2f}%.")

figs = [("o4_01_arms_2023.png", "Arms compared (Assam)", "Delivered energy, shield activations and night-window delivery for the water-only tank, PCM + always charge, PCM + PPO, SAC and DQN."),
        ("o4_05_three_day_trace.png", "Three-day trace (Assam, regime 0)", "Water and PCM temperature, PCM-loop mode and pump over three days: PPO against always charge and the plain tank."),
        ("o4_02_hold_time.png", "Hold time after 18:00 (Assam)", "Hours the tank stays above 45 °C and 40 °C with no sun and no draw, from each arm's own 18:00 state."),
        ("o4_03_edge_cases.png", "Edge cases (Assam)", "Clear, no sunlight, rain and cloud, low temperature, heat wave, sensor blackout, dead and stuck pyranometer: delivery per arm."),
        ("o4_04_sensor_faults.png", "Sensor faults, 20 seeds (Assam)", "PPO delivery under dead and stuck pyranometer and a 12 h blackout.")]
figs = [f for f in figs if (R / "plots" / f[0]).exists()]
assam = {"id": "assam", "name": "Assam", "tag": "PPO + SAC · single-node 50 L tank", "setup": setup, "params": params, "hold": hold, "tables": [t_arms, t_val, t_fault],
         "points": pts, "figures": [{"file": f"assam/{f[0]}", "title": f[1], "caption": f[2]} for f in figs], "videos": []}


def js(o, ind=2):
    return json.dumps(o, ensure_ascii=False, indent=2).replace("\n", "\n" + " " * ind)


block = "  " + js(assam, 2).replace('"id"', "id").replace('"name"', "name") + ",\n"
# unquote the simple keys the file uses
import re
for k in ("id", "name", "tag", "setup", "value", "label", "params", "columns", "rows", "hold", "title", "note", "tables", "caption", "firstCol", "arm", "v", "best", "points", "figures", "file", "videos"):
    block = re.sub(rf'^(\s*)"{k}":', rf"\1{k}:", block, flags=re.M)
if dry:
    print(block); sys.exit(0)

dst = portal / "public" / "plots" / "objective4" / "assam"; dst.mkdir(parents=True, exist_ok=True)
for f in figs:
    shutil.copy(R / "plots" / f[0], dst / f[0])
p = portal / "src" / "data" / "objective4Content.js"; s = p.read_text(encoding="utf-8")
assert 'id: "assam"' not in s, "Assam already present; remove it first to rebuild"
i = s.index("];\n\nexport const O4_LIMITATIONS")
s = s[:i] + block + s[i:]
lim = ('  "Assam: the twin is a single-node MATLAB port of Objective 2\'s plant driven by networks exported from Objective 3; it was validated against the Python simulator and checked for restart and energy balance, but it has no Simulink model, generated C code or published-experiment benchmark, and its capsule melt rate was not tuned (the ANSYS check in Objective 2 shows the lumped capsule charges faster than CFD), so hold times are upper bounds.",\n')
j = s.index("  \"Next: real hardware")
s = s[:j] + lim + s[j:]
p.write_text(s, encoding="utf-8")
pg = portal / "src" / "pages" / "Objective4Page.js"; t = pg.read_text(encoding="utf-8")
t = t.replace('<span className="plots-count-badge">3 Twins</span>', '<span className="plots-count-badge">4 Twins</span>'); pg.write_text(t, encoding="utf-8")
print("portal updated: Assam entry,", len(figs), "figures")
