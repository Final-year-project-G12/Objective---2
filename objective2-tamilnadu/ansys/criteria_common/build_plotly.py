"""ansys/criteria_common/build_plotly.py -> CRITERIA_interactive.html
Interactive Plotly page: how the 7 criteria differ and how the optimum is selected.
Reads result files only (results/*.csv, criteria_*/node_model_*, Fluent time series when present).
Run: python ansys/criteria_common/build_plotly.py
"""
import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parents[2]
ANS = ROOT / "ansys"
res = ROOT / "results"
win = pd.read_csv(res / "c16_funnel_winners.csv")
w0 = win[win.regime == 0].iloc[0]
band = float(w0.band_kWh)                                    # core repeatability band of the winning pair (c15)
pool = pd.read_csv(res / "c16_select_eval_all.csv")
pool = pool[pool.regime == 0]
doe = pd.read_csv(res / "c9_l5_doe_r0_p3.csv")
doe = doe[(doe.valid == True) & (doe.feasible == True)]                          # noqa: E712
S = []
for f in sorted(ANS.glob("regime0/criteria_[0-9]_*")):
    c = json.loads((f / "criteria.json").read_text())
    n = json.loads((f / "node_model_results.json").read_text())
    S.append((f, c, n))
COL = ["#2ca02c", "#1f77b4", "#d62728", "#ff7f0e", "#9467bd", "#8c564b", "#e377c2"]


def short(c):
    return c["title"].split(". ", 1)[1]


def hov(c, n):
    return (f"<b>{c['title']}</b><br>R_in {c['design']['R_in']*1000:.0f} mm, N {n['N']}, PCM {n['pcm_mass_kg']:.1f} kg<br>"
            f"flow {c['design']['flow']:.4f}, {c['design']['arrangement']}<br>g_window {n['g_window_kWh_yr']:.1f} kWh/yr "
            f"({n['pct_of_optimal_gain']:.0f} % of optimal)<br>{n['verdict']}")


leader = float(w0.leader_gain)
tied = pool[(pool.S1 == True) & (pool.g_window_mean >= leader - band)]           # noqa: E712
figs = []

# 1 -- the search space: designs simulated, with the 7 criteria on top
f1 = go.Figure()
f1.add_trace(go.Scatter(
    x=100 * doe.fraction, y=doe.g_window_mean, mode="markers", name=f"{len(doe)} Sobol DOE designs (explore years)",
    marker=dict(size=6, color=doe.R_in_m * 1000, colorscale="Viridis", colorbar=dict(title="R_in mm"), opacity=.7),
    text=[f"R {r*1000:.0f} mm, N {nn:.0f}, {a}" for r, nn, a in zip(doe.R_in_m, doe.N, doe.arrangement)],
    hovertemplate="%{text}<br>PCM share %{x:.1f} %<br>gain %{y:.0f}<extra>DOE</extra>"))
f1.add_trace(go.Scatter(
    x=100 * pool.fraction, y=pool.g_window_mean, mode="markers", name=f"{len(pool)} funnel candidates (select years)",
    marker=dict(size=8, symbol="diamond-open", color="black"),
    text=[f"{m}: R {r*1000:.0f} mm, N {nn:.0f}, {a}" for m, r, nn, a in zip(pool.pcm, pool.R_in_m, pool.N, pool.arrangement)],
    hovertemplate="%{text}<br>gain %{y:.0f}<extra>candidate</extra>"))
for (f, c, n), col in zip(S, COL):
    f1.add_trace(go.Scatter(
        x=[c["fraction_pct"]], y=[n["g_window_kWh_yr"]], mode="markers+text", text=[c["title"].split(".")[0]],
        textposition="top center", name=c["title"],
        marker=dict(size=18, symbol="star", color=col, line=dict(width=1.5, color="black")),
        hovertext=hov(c, n), hoverinfo="text"))
f1.add_hline(y=band, line_dash="dash", line_color="red", annotation_text=f"noise band {band:.1f} kWh")
f1.add_hline(y=leader - band, line_dash="dash", line_color="orange", annotation_text=f"tied with the leader above {leader-band:.0f}")
f1.update_layout(title="1. Where each criteria sits in the design space (more PCM = more gain, up to the 40 % cap)",
                 xaxis_title="PCM share of tank [%]", yaxis_title="extra delivered heat vs plain tank [kWh/yr]", height=600)
figs.append(f1)

# 2 -- selection funnel (S0 / S1 / S2 as frozen in scripts/c16_l7_funnel.py)
steps = [("full-fidelity candidates", len(pool)), ("S0: feasible, inside safety limits", int(pool.S0.sum())),
         (f"S1: worst-anchor gain beyond the band", int(pool.S1.sum())), ("tied within one band of the leader", len(tied)),
         ("S2: lowest overheat, then smallest PCM", 1)]
f2 = go.Figure(go.Funnel(y=[x[0] for x in steps], x=[x[1] for x in steps], textinfo="value+percent initial",
                         marker=dict(color="#2ca02c")))
f2.update_layout(title=f"2. How the optimum is selected (regime 0, three PCMs) -> {w0.pcm}, N={int(w0.N)}", height=480)
figs.append(f2)

# 3 -- compare parameters / objectives
labs = [short(c) for _, c, _ in S]
f3 = make_subplots(rows=2, cols=3, vertical_spacing=.25,
                   subplot_titles=("g_window kWh/yr (higher better)", "PCM mass kg", "d_overheat h/yr (lower better)",
                                   "capsules N (real)", "flow kg/s", "peak PCM temp C (limit 65)"))
vals = [[n["g_window_kWh_yr"] for _, _, n in S], [n["pcm_mass_kg"] for _, _, n in S], [n["d_overheat_h_yr"] for _, _, n in S],
        [n["N"] for _, _, n in S], [c["design"]["flow"] for _, c, _ in S], [n["t_pcm_max_C"] for _, _, n in S]]
for i, v in enumerate(vals):
    f3.add_trace(go.Bar(x=labs, y=v, marker_color=COL, showlegend=False, text=[f"{x:.3g}" for x in v], textposition="outside"),
                 row=i // 3 + 1, col=i % 3 + 1)
f3.update_layout(title="3. How the parameters and objectives differ between criteria", height=720)
figs.append(f3)

# 4 -- one sunny day
f4 = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=.06,
                   subplot_titles=("outlet (top) water temperature [C]", "PCM temperature [C]", "PCM melt fraction"))
xlab = []
for i, ((f, c, n), col) in enumerate(zip(S, COL)):
    d = pd.read_csv(f / "node_model_day.csv")
    x = list(range(len(d)))
    xlab = [f"{h:02d}:00" for h in d.hour_of_day]
    f4.add_trace(go.Scatter(x=x, y=d.T_out_design_C, name=short(c), legendgroup=c["key"],
                            line=dict(color=col, width=3 if i == 0 else 2)), 1, 1)
    f4.add_trace(go.Scatter(x=x, y=d.T_pcm_C, name=short(c), legendgroup=c["key"], showlegend=False, line=dict(color=col)), 2, 1)
    f4.add_trace(go.Scatter(x=x, y=d.f_melt, name=short(c), legendgroup=c["key"], showlegend=False, line=dict(color=col)), 3, 1)
d0 = pd.read_csv(S[0][0] / "node_model_day.csv")
f4.add_trace(go.Scatter(x=list(range(len(d0))), y=d0.T_out_plain_C, name="plain water tank (optimal's flow)",
                        line=dict(color="black", dash="dash")), 1, 1)
f4.add_hline(y=45, line_dash="dot", row=1, col=1, annotation_text="45 C target")
f4.add_hline(y=58, line_dash="dot", row=2, col=1, annotation_text="PureTemp 58 Tm")
f4.update_xaxes(tickvals=list(range(0, len(xlab), 3)), ticktext=xlab[::3], row=3, col=1)
f4.update_layout(title="4. One sunny day + night (click the legend to hide/show; 18:00-09:00 is the scored window)", height=850)
figs.append(f4)

# 5 -- Fluent whole-tank discharge (only criteria that have been run)
fl = [(f, c) for f, c, _ in S if list(f.glob("*_discharge_timeseries.csv"))]
if fl:
    f5 = make_subplots(rows=1, cols=3, subplot_titles=("tank water mean T [C]", "capsule mean T [C]", "PCM liquid fraction"))
    for f, c in fl:
        d = pd.read_csv(list(f.glob("*_discharge_timeseries.csv"))[0])
        col = COL[int(c["key"].split("_")[1])]
        for j, y in enumerate(("water_avg_C", "pcm_avg_C", "liquid_fraction")):
            f5.add_trace(go.Scatter(x=d.minute, y=d[y], name=f"{short(c)} ({c['proxy']['drawn_capsules']} drawn)",
                                    legendgroup=c["key"], showlegend=(j == 0), line=dict(color=col)), 1, j + 1)
    f5.update_xaxes(title_text="simulated minutes")
    f5.update_layout(title="5. ANSYS Fluent whole-tank discharge (criteria run so far)", height=480)
    figs.append(f5)

html = ["<html><head><meta charset='utf-8'><title>Objective 2 criteria study</title></head>"
        "<body style='font-family:sans-serif;max-width:1250px;margin:auto'>",
        "<h1>Objective 2 - what if the design is not the optimum?</h1><p>Regime 0, PureTemp 58, 100 L tank, 2.0 m2 collector, 175 L/day. "
        "Every point is a real simulator run; the optimiser's choice is the green star (criteria 0).</p>"]
for i, fg in enumerate(figs):
    html.append(fg.to_html(full_html=False, include_plotlyjs="cdn" if i == 0 else False))
html.append("</body></html>")
out = Path(__file__).with_name("CRITERIA_interactive.html")
out.write_text("\n".join(html), encoding="utf-8")
print(out, out.stat().st_size // 1024, "KB")
